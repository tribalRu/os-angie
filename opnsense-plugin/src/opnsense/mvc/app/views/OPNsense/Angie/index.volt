<script>
    $(document).ready(function () {
        var selectedSite = '';

        function showFeedback(kind, text) {
            $('#angie-feedback').removeClass('alert-danger alert-success alert-info alert-warning')
                .addClass('alert-' + kind).text(text).show();
        }

        function showOutput(title, text) {
            $('#angie-output-title').text(title);
            $('#angie-output-body').text(text);
            $('#angie-output').modal('show');
        }

        function failMessage(xhr, fallback) {
            return (xhr && xhr.responseJSON && xhr.responseJSON.message) ? xhr.responseJSON.message : fallback;
        }

        /* ---------- grids ---------- */
        function makeGrid(id, base, requestHandler) {
            var options = {responsive: true};
            if (requestHandler) {
                options.requestHandler = requestHandler;
            }
            return $(id).UIBootgrid({
                search: base + 'search/', get: base + 'get/', set: base + 'set/',
                add: base + 'add/', del: base + 'del/', toggle: base + 'toggle/',
                options: options
            });
        }
        function bySite(request) {
            if (selectedSite !== '') {
                request['site'] = selectedSite;
            }
            return request;
        }

        makeGrid('#grid-sites', '/api/angie/site/').on('loaded.rs.jquery.bootgrid', loadSiteOptions);
        makeGrid('#grid-backends', '/api/angie/backend/', bySite);
        makeGrid('#grid-routes', '/api/angie/route/', bySite);
        makeGrid('#grid-headers', '/api/angie/header/', bySite);
        makeGrid('#grid-modules', '/api/angie/module/');

        function loadSiteOptions() {
            ajaxCall('/api/angie/site/search/', {rowCount: -1, current: 1}, function (data) {
                var select = $('#siteFilter').empty();
                select.append($('<option>').val('').text('{{ lang._("All sites") }}'));
                var found = false;
                $.each((data && data.rows) || [], function (i, row) {
                    select.append($('<option>').val(row.uuid).text(row.name));
                    if (row.uuid === selectedSite) {
                        found = true;
                    }
                });
                if (!found) {
                    selectedSite = '';
                }
                select.val(selectedSite).selectpicker('refresh');
            });
        }
        $('#siteFilter').on('changed.bs.select', function () {
            selectedSite = $(this).val() || '';
            $('#grid-backends, #grid-routes, #grid-headers').bootgrid('reload');
        });

        /* preselect the filtered site when a sub-table dialog opens */
        function prefillSite(dialogId, fieldId) {
            $(dialogId).on('shown.bs.modal', function () {
                var field = $(document.getElementById(fieldId));
                if (selectedSite !== '' && !field.val()) {
                    field.selectpicker('val', selectedSite).selectpicker('refresh');
                }
            });
        }
        prefillSite('#DialogBackend', 'backend.site');
        prefillSite('#DialogRoute', 'route.site');
        prefillSite('#DialogHeader', 'header.site');

        /* ---------- status, conflicts ---------- */
        function summary(info, label) {
            if (!info) {
                return '{{ lang._("Not applied yet") }}';
            }
            return (info.enabled ? '{{ lang._("Enabled") }}' : '{{ lang._("Disabled") }}') +
                ' | ' + info.sites + ' {{ lang._("site(s)") }}' + (label ? ' | ' + label : '');
        }

        function refreshStatus() {
            ajaxGet('/api/angie/service/status', {}, function (data) {
                var running = Boolean(data && data.running);
                $('#angie-service-state')
                    .removeClass('label-success label-danger label-default')
                    .addClass(running ? 'label-success' : 'label-default')
                    .text(running ? '{{ lang._("Running") }} (PID ' + (data.pid || '?') + ')' : '{{ lang._("Stopped") }}');
                var listens = (data && data.active_listens) || [];
                $('#angie-active-listen').text(listens.length ? listens.join(', ') : '{{ lang._("Not listening") }}');
                $('#angie-applied-summary').text(summary(data && data.applied, data && data.applied ? data.applied.applied_at : ''));
                $('#angie-saved-summary').text(data && data.saved ? summary(data.saved) : '-');
                $('#angie-unapplied-warning').toggle(Boolean(data && data.unapplied_changes));
            });
        }

        function refreshConflicts() {
            ajaxGet('/api/angie/validate/conflicts', {}, function (data) {
                var box = $('#angie-conflicts').empty();
                var conflicts = (data && data.conflicts) || [];
                if (!conflicts.length) {
                    box.hide();
                    return;
                }
                box.append($('<strong>').text('{{ lang._("These listen addresses are already used by other processes:") }}'));
                var list = $('<ul>');
                $.each(conflicts, function (i, c) {
                    list.append($('<li>').text(c.listen + ' - ' + c.process + ' (PID ' + c.pid + ')'));
                });
                box.append(list).show();
            });
        }

        function refreshAll() {
            refreshStatus();
            refreshConflicts();
        }

        /* ---------- settings form ---------- */
        mapDataToFormUI({'frm_Settings': '/api/angie/settings/get'}).done(function () {
            formatTokenizersUI();
            $('.selectpicker').selectpicker('refresh');
            refreshAll();
        });

        $('#saveSettings').click(function () {
            saveFormToEndpoint('/api/angie/settings/set', 'frm_Settings', function () {
                showFeedback('info', '{{ lang._("Settings saved. The running Angie process was not changed. Click Apply to activate.") }}');
                refreshAll();
            }, false);
        });

        /* ---------- toolbar ---------- */
        $('#applyAct').click(function () {
            $('#angie-feedback').hide();
            $('#applyAct_progress').addClass('fa fa-spinner fa-pulse');
            ajaxCall('/api/angie/service/reconfigure', {}, function (data) {
                $('#applyAct_progress').removeClass('fa fa-spinner fa-pulse');
                var ok = data && data.status === 'ok';
                showFeedback(ok ? 'success' : 'danger',
                    (data && data.message) || (ok ? '{{ lang._("Configuration verified and applied.") }}'
                        : '{{ lang._("Apply failed. Active configuration preserved.") }}'));
                refreshAll();
            }).fail(function (xhr) {
                $('#applyAct_progress').removeClass('fa fa-spinner fa-pulse');
                showFeedback('danger', failMessage(xhr, '{{ lang._("Apply failed. Active configuration preserved.") }}'));
                refreshAll();
            });
        });

        $('#previewAct').click(function () {
            ajaxCall('/api/angie/validate/preview', {}, function (data) {
                showOutput('{{ lang._("Generated configuration") }}', (data && data.config) || '');
            }).fail(function (xhr) {
                showFeedback('danger', failMessage(xhr, '{{ lang._("Could not generate the configuration.") }}'));
            });
        });

        $('#diffAct').click(function () {
            ajaxCall('/api/angie/validate/diff', {}, function (data) {
                showOutput('{{ lang._("What changes on Apply") }}',
                    data && data.changed ? data.diff : '{{ lang._("No differences: the saved settings produce the running configuration.") }}');
            }).fail(function (xhr) {
                showFeedback('danger', failMessage(xhr, '{{ lang._("Could not compare the configurations.") }}'));
            });
        });

        $('#validateAct').click(function () {
            ajaxCall('/api/angie/validate/validate', {}, function (data) {
                if (data && data.ok) {
                    showFeedback('success', '{{ lang._("The saved settings pass the Angie configuration test. Nothing was applied.") }}');
                } else {
                    showFeedback('danger', ((data && data.summary) || (data && data.message) || '{{ lang._("Configuration test failed.") }}'));
                }
            }).fail(function (xhr) {
                showFeedback('danger', failMessage(xhr, '{{ lang._("Configuration test failed.") }}'));
            });
        });

        /* ---------- modules ---------- */
        $('#discoverModules').click(function () {
            ajaxGet('/api/angie/module/discover', {}, function (data) {
                var body = $('#installed-modules tbody').empty();
                $.each((data && data.modules) || [], function (i, m) {
                    var add = $('<button type="button" class="btn btn-xs btn-default">')
                        .append($('<span class="fa fa-plus">')).on('click', function () {
                            ajaxCall('/api/angie/module/add/', {module: {file: m.file, enabled: '1', order: '10'}}, function (res) {
                                var saved = res && res.result === 'saved';
                                showFeedback(saved ? 'info' : 'danger',
                                    saved ? '{{ lang._("Module added. Click Apply to load it.") }}'
                                          : '{{ lang._("Module could not be added.") }}');
                                $('#grid-modules').bootgrid('reload');
                            });
                        });
                    body.append($('<tr>')
                        .append($('<td>').text(m.file))
                        .append($('<td>').text(m.known ? m.description : '{{ lang._("not verified") }}'))
                        .append($('<td>').text((m.requires || []).join(', ')))
                        .append($('<td>').append(add)));
                });
                $('#installed-modules').toggle(body.children().length > 0);
                if (!body.children().length) {
                    showFeedback('info', '{{ lang._("No dynamic modules are installed.") }}');
                }
            });
        });

        $('a[data-toggle="tab"]').on('shown.bs.tab', function () {
            $('#grid-sites, #grid-backends, #grid-routes, #grid-headers, #grid-modules').each(function () {
                if ($(this).is(':visible')) {
                    $(this).bootgrid('reload');
                }
            });
        });
        refreshAll();
    });
</script>

<div class="content-box __mb">
    <div class="content-box-main">
        <div class="table-responsive">
            <table class="table table-condensed table-striped">
                <tbody>
                    <tr>
                        <td style="width: 240px;"><strong>{{ lang._('Actual Service Status') }}</strong></td>
                        <td><span id="angie-service-state" class="label label-default">{{ lang._('Checking...') }}</span>
                            &nbsp;<code id="angie-active-listen">-</code></td>
                    </tr>
                    <tr>
                        <td><strong>{{ lang._('Last Applied Configuration') }}</strong></td>
                        <td><code id="angie-applied-summary">-</code></td>
                    </tr>
                    <tr>
                        <td><strong>{{ lang._('Saved Settings (Draft)') }}</strong></td>
                        <td><code id="angie-saved-summary">-</code></td>
                    </tr>
                </tbody>
            </table>
        </div>
        <div id="angie-unapplied-warning" class="alert alert-warning" style="display:none; margin: 10px 15px;">
            {{ lang._('Saved settings differ from the applied configuration. Use "What changes" to review, then Apply.') }}
        </div>
        <div id="angie-conflicts" class="alert alert-warning" style="display:none; margin: 10px 15px;"></div>
        <div id="angie-feedback" class="alert" style="display:none; margin: 10px 15px;"></div>
        <div class="col-md-12 __mb">
            <button class="btn btn-default" id="previewAct" type="button"><b>{{ lang._('Show configuration') }}</b></button>
            <button class="btn btn-default" id="diffAct" type="button"><b>{{ lang._('What changes') }}</b></button>
            <button class="btn btn-default" id="validateAct" type="button"><b>{{ lang._('Validate') }}</b></button>
            <button class="btn btn-primary" id="applyAct" type="button"><b>{{ lang._('Apply') }}</b> <i id="applyAct_progress"></i></button>
        </div>
    </div>
</div>

<ul class="nav nav-tabs" data-tabs="tabs" id="maintabs">
    <li class="active"><a data-toggle="tab" href="#tab-sites">{{ lang._('Sites') }}</a></li>
    <li><a data-toggle="tab" href="#tab-modules">{{ lang._('Modules') }}</a></li>
    <li><a data-toggle="tab" href="#tab-settings">{{ lang._('Settings') }}</a></li>
</ul>

<div class="tab-content content-box">
    <div id="tab-sites" class="tab-pane fade in active">
        <div class="col-md-12"><h3>{{ lang._('Sites') }}</h3></div>
        <table id="grid-sites" class="table table-condensed table-hover table-striped table-responsive" data-editDialog="DialogSite">
            <thead>
                <tr>
                    <th data-column-id="uuid" data-type="string" data-identifier="true" data-visible="false">{{ lang._('ID') }}</th>
                    <th data-column-id="enabled" data-width="6em" data-type="string" data-formatter="rowtoggle">{{ lang._('Enabled') }}</th>
                    <th data-column-id="name" data-type="string">{{ lang._('Name') }}</th>
                    <th data-column-id="hostnames" data-type="string">{{ lang._('Host names') }}</th>
                    <th data-column-id="listen" data-type="string">{{ lang._('Listen') }}</th>
                    <th data-column-id="default_server" data-width="8em" data-type="boolean" data-formatter="boolean">{{ lang._('Default') }}</th>
                    <th data-column-id="commands" data-width="9em" data-formatter="commands" data-sortable="false">{{ lang._('Commands') }}</th>
                </tr>
            </thead>
            <tbody></tbody>
            <tfoot>
                <tr><td></td><td colspan="6">
                    <button data-action="add" type="button" class="btn btn-xs btn-primary"><span class="fa fa-plus"></span></button>
                    <button data-action="deleteSelected" type="button" class="btn btn-xs btn-default"><span class="fa fa-trash-o"></span></button>
                </td></tr>
            </tfoot>
        </table>

        <div class="col-md-12">
            <hr/>
            <label for="siteFilter">{{ lang._('Show the details of') }}</label>
            <select id="siteFilter" class="selectpicker" data-width="320px"></select>
        </div>

        <div class="col-md-12"><h3>{{ lang._('Backends') }}</h3></div>
        <table id="grid-backends" class="table table-condensed table-hover table-striped table-responsive" data-editDialog="DialogBackend">
            <thead>
                <tr>
                    <th data-column-id="uuid" data-type="string" data-identifier="true" data-visible="false">{{ lang._('ID') }}</th>
                    <th data-column-id="site" data-type="string">{{ lang._('Site') }}</th>
                    <th data-column-id="host" data-type="string">{{ lang._('Host') }}</th>
                    <th data-column-id="port" data-width="6em" data-type="numeric">{{ lang._('Port') }}</th>
                    <th data-column-id="weight" data-width="6em" data-type="numeric">{{ lang._('Weight') }}</th>
                    <th data-column-id="backup" data-width="6em" data-type="boolean" data-formatter="boolean">{{ lang._('Backup') }}</th>
                    <th data-column-id="down" data-width="6em" data-type="boolean" data-formatter="boolean">{{ lang._('Down') }}</th>
                    <th data-column-id="commands" data-width="9em" data-formatter="commands" data-sortable="false">{{ lang._('Commands') }}</th>
                </tr>
            </thead>
            <tbody></tbody>
            <tfoot>
                <tr><td></td><td colspan="7">
                    <button data-action="add" type="button" class="btn btn-xs btn-primary"><span class="fa fa-plus"></span></button>
                    <button data-action="deleteSelected" type="button" class="btn btn-xs btn-default"><span class="fa fa-trash-o"></span></button>
                </td></tr>
            </tfoot>
        </table>

        <div class="col-md-12"><h3>{{ lang._('Routes') }}</h3>
            <p class="text-muted">{{ lang._('Without a route for "/", the site proxies everything to its backends.') }}</p></div>
        <table id="grid-routes" class="table table-condensed table-hover table-striped table-responsive" data-editDialog="DialogRoute">
            <thead>
                <tr>
                    <th data-column-id="uuid" data-type="string" data-identifier="true" data-visible="false">{{ lang._('ID') }}</th>
                    <th data-column-id="enabled" data-width="6em" data-type="string" data-formatter="rowtoggle">{{ lang._('Enabled') }}</th>
                    <th data-column-id="site" data-type="string">{{ lang._('Site') }}</th>
                    <th data-column-id="match" data-width="8em" data-type="string">{{ lang._('Match') }}</th>
                    <th data-column-id="path" data-type="string">{{ lang._('Path') }}</th>
                    <th data-column-id="action" data-width="8em" data-type="string">{{ lang._('Action') }}</th>
                    <th data-column-id="target" data-type="string">{{ lang._('Target') }}</th>
                    <th data-column-id="websocket" data-width="8em" data-type="boolean" data-formatter="boolean">{{ lang._('WebSocket') }}</th>
                    <th data-column-id="commands" data-width="9em" data-formatter="commands" data-sortable="false">{{ lang._('Commands') }}</th>
                </tr>
            </thead>
            <tbody></tbody>
            <tfoot>
                <tr><td></td><td colspan="8">
                    <button data-action="add" type="button" class="btn btn-xs btn-primary"><span class="fa fa-plus"></span></button>
                    <button data-action="deleteSelected" type="button" class="btn btn-xs btn-default"><span class="fa fa-trash-o"></span></button>
                </td></tr>
            </tfoot>
        </table>

        <div class="col-md-12"><h3>{{ lang._('Headers') }}</h3></div>
        <table id="grid-headers" class="table table-condensed table-hover table-striped table-responsive" data-editDialog="DialogHeader">
            <thead>
                <tr>
                    <th data-column-id="uuid" data-type="string" data-identifier="true" data-visible="false">{{ lang._('ID') }}</th>
                    <th data-column-id="site" data-type="string">{{ lang._('Site') }}</th>
                    <th data-column-id="route" data-type="string">{{ lang._('Route') }}</th>
                    <th data-column-id="direction" data-width="9em" data-type="string">{{ lang._('Direction') }}</th>
                    <th data-column-id="name" data-type="string">{{ lang._('Name') }}</th>
                    <th data-column-id="value" data-type="string">{{ lang._('Value') }}</th>
                    <th data-column-id="commands" data-width="9em" data-formatter="commands" data-sortable="false">{{ lang._('Commands') }}</th>
                </tr>
            </thead>
            <tbody></tbody>
            <tfoot>
                <tr><td></td><td colspan="6">
                    <button data-action="add" type="button" class="btn btn-xs btn-primary"><span class="fa fa-plus"></span></button>
                    <button data-action="deleteSelected" type="button" class="btn btn-xs btn-default"><span class="fa fa-trash-o"></span></button>
                </td></tr>
            </tfoot>
        </table>
    </div>

    <div id="tab-modules" class="tab-pane fade in">
        <div class="col-md-12"><h3>{{ lang._('Dynamic modules') }}</h3>
            <p class="text-muted">{{ lang._('Modules are installed as packages by the administrator. Here you choose which installed modules Angie loads and in which order.') }}</p></div>
        <table id="grid-modules" class="table table-condensed table-hover table-striped table-responsive" data-editDialog="DialogModule">
            <thead>
                <tr>
                    <th data-column-id="uuid" data-type="string" data-identifier="true" data-visible="false">{{ lang._('ID') }}</th>
                    <th data-column-id="enabled" data-width="6em" data-type="string" data-formatter="rowtoggle">{{ lang._('Enabled') }}</th>
                    <th data-column-id="file" data-type="string">{{ lang._('File') }}</th>
                    <th data-column-id="order" data-width="8em" data-type="numeric">{{ lang._('Order') }}</th>
                    <th data-column-id="commands" data-width="9em" data-formatter="commands" data-sortable="false">{{ lang._('Commands') }}</th>
                </tr>
            </thead>
            <tbody></tbody>
            <tfoot>
                <tr><td></td><td colspan="4">
                    <button data-action="add" type="button" class="btn btn-xs btn-primary"><span class="fa fa-plus"></span></button>
                    <button data-action="deleteSelected" type="button" class="btn btn-xs btn-default"><span class="fa fa-trash-o"></span></button>
                    <button id="discoverModules" type="button" class="btn btn-xs btn-default">{{ lang._('Show installed modules') }}</button>
                </td></tr>
            </tfoot>
        </table>
        <div class="col-md-12">
            <table id="installed-modules" class="table table-condensed table-striped" style="display:none;">
                <thead><tr>
                    <th>{{ lang._('File') }}</th><th>{{ lang._('Description') }}</th><th>{{ lang._('Needs') }}</th><th></th>
                </tr></thead>
                <tbody></tbody>
            </table>
        </div>
    </div>

    <div id="tab-settings" class="tab-pane fade in">
        {{ partial("layout_partials/base_form", ['fields': settingsForm, 'id': 'frm_Settings']) }}
        <div class="col-md-12 __mt">
            <button class="btn btn-primary" id="saveSettings" type="button"><b>{{ lang._('Save') }}</b></button>
        </div>
    </div>
</div>

<div class="modal fade" id="angie-output" tabindex="-1" role="dialog">
    <div class="modal-dialog modal-lg" role="document">
        <div class="modal-content">
            <div class="modal-header">
                <button type="button" class="close" data-dismiss="modal" aria-label="Close"><span aria-hidden="true">&times;</span></button>
                <h4 class="modal-title" id="angie-output-title"></h4>
            </div>
            <div class="modal-body"><pre id="angie-output-body" style="max-height: 60vh; overflow: auto;"></pre></div>
            <div class="modal-footer">
                <button type="button" class="btn btn-default" data-dismiss="modal">{{ lang._('Close') }}</button>
            </div>
        </div>
    </div>
</div>

{{ partial("layout_partials/base_dialog", ['fields': dialogSite, 'id': 'DialogSite', 'label': lang._('Edit site')]) }}
{{ partial("layout_partials/base_dialog", ['fields': dialogBackend, 'id': 'DialogBackend', 'label': lang._('Edit backend')]) }}
{{ partial("layout_partials/base_dialog", ['fields': dialogRoute, 'id': 'DialogRoute', 'label': lang._('Edit route')]) }}
{{ partial("layout_partials/base_dialog", ['fields': dialogHeader, 'id': 'DialogHeader', 'label': lang._('Edit header')]) }}
{{ partial("layout_partials/base_dialog", ['fields': dialogModule, 'id': 'DialogModule', 'label': lang._('Edit module')]) }}
