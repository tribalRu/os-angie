<script>
    $(document).ready(function () {
        var siteUuid = '{{ siteUuid }}';

        /* load both forms of the site and show its name in the heading */
        mapDataToFormUI({
            'frm_SiteGeneral': '/api/angie/site/get/' + siteUuid,
            'frm_SiteAdvanced': '/api/angie/site/get/' + siteUuid
        }).done(function (data) {
            formatTokenizersUI();
            $('.selectpicker').selectpicker('refresh');
        });
        ajaxGet('/api/angie/site/get/' + siteUuid, {}, function (data) {
            var name = data && data.site && data.site.name;
            $('#site-title').text(name ? name : '{{ lang._("Site") }}');
        });

        function save(formId, done) {
            saveFormToEndpoint('/api/angie/site/set/' + siteUuid, formId, function () {
                window.angieFeedback('info', '{{ lang._("Site saved. The running Angie process was not changed. Click Apply to activate.") }}');
                window.angieRefresh();
                if (done) {
                    done();
                }
            }, false);
        }
        $('#saveSiteGeneral').click(function () {
            save('frm_SiteGeneral', function () {
                ajaxGet('/api/angie/site/get/' + siteUuid, {}, function (data) {
                    $('#site-title').text((data && data.site && data.site.name) || '');
                });
            });
        });
        $('#saveSiteAdvanced').click(function () {
            save('frm_SiteAdvanced');
        });

        /* tables of this site only */
        function ofThisSite(request) {
            request['site'] = siteUuid;
            return request;
        }
        makeGrid('#grid-backends', '/api/angie/backend/', ofThisSite);
        makeGrid('#grid-routes', '/api/angie/route/', ofThisSite);
        makeGrid('#grid-headers', '/api/angie/header/', ofThisSite);

        /* new rows always belong to this site: preselect it and hide the choice */
        function pinSite(dialogId, fieldId) {
            $(dialogId).on('shown.bs.modal', function () {
                var field = $(document.getElementById(fieldId));
                field.selectpicker('val', siteUuid).selectpicker('refresh');
                $(document.getElementById('row_' + fieldId)).hide();
            });
        }
        pinSite('#DialogBackend', 'backend.site');
        pinSite('#DialogRoute', 'route.site');
        pinSite('#DialogHeader', 'header.site');

        $('a[data-toggle="tab"]').on('shown.bs.tab', function () {
            $('#grid-backends, #grid-routes, #grid-headers').each(function () {
                if ($(this).is(':visible')) {
                    $(this).bootgrid('reload');
                }
            });
        });
    });
</script>

{{ partial('OPNsense/Angie/applybar') }}

<div class="content-box">
    <div class="col-md-12">
        <p><a href="/ui/angie/sites"><span class="fa fa-arrow-left"></span> {{ lang._('All sites') }}</a></p>
        <h3 id="site-title">{{ lang._('Site') }}</h3>
    </div>

    <ul class="nav nav-tabs" data-tabs="tabs" id="sitetabs">
        <li class="active"><a data-toggle="tab" href="#tab-general">{{ lang._('General') }}</a></li>
        <li><a data-toggle="tab" href="#tab-backends">{{ lang._('Backends') }}</a></li>
        <li><a data-toggle="tab" href="#tab-routes">{{ lang._('Routes') }}</a></li>
        <li><a data-toggle="tab" href="#tab-headers">{{ lang._('Headers') }}</a></li>
        <li><a data-toggle="tab" href="#tab-advanced">{{ lang._('Advanced') }}</a></li>
    </ul>

    <div class="tab-content">
        <div id="tab-general" class="tab-pane fade in active">
            {{ partial("layout_partials/base_form", ['fields': formSiteGeneral, 'id': 'frm_SiteGeneral']) }}
            <div class="col-md-12 __mt __mb">
                <button class="btn btn-primary" id="saveSiteGeneral" type="button"><b>{{ lang._('Save') }}</b></button>
            </div>
        </div>

        <div id="tab-backends" class="tab-pane fade in">
            <div class="col-md-12">
                <p class="text-muted">{{ lang._('Servers that receive the requests of this site. Several backends are balanced; mark one as backup or down as needed.') }}</p>
            </div>
            <table id="grid-backends" class="table table-condensed table-hover table-striped table-responsive" data-editDialog="DialogBackend">
                <thead>
                    <tr>
                        <th data-column-id="uuid" data-type="string" data-identifier="true" data-visible="false">{{ lang._('ID') }}</th>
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
                    <tr><td></td><td colspan="6">
                        <button data-action="add" type="button" class="btn btn-xs btn-primary"><span class="fa fa-plus"></span></button>
                        <button data-action="deleteSelected" type="button" class="btn btn-xs btn-default"><span class="fa fa-trash-o"></span></button>
                    </td></tr>
                </tfoot>
            </table>
        </div>

        <div id="tab-routes" class="tab-pane fade in">
            <div class="col-md-12">
                <p class="text-muted">{{ lang._('Without a route for "/", the site proxies everything to its backends. Add routes for other paths, redirects or fixed answers.') }}</p>
            </div>
            <table id="grid-routes" class="table table-condensed table-hover table-striped table-responsive" data-editDialog="DialogRoute">
                <thead>
                    <tr>
                        <th data-column-id="uuid" data-type="string" data-identifier="true" data-visible="false">{{ lang._('ID') }}</th>
                        <th data-column-id="enabled" data-width="6em" data-type="string" data-formatter="rowtoggle">{{ lang._('Enabled') }}</th>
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
                    <tr><td></td><td colspan="7">
                        <button data-action="add" type="button" class="btn btn-xs btn-primary"><span class="fa fa-plus"></span></button>
                        <button data-action="deleteSelected" type="button" class="btn btn-xs btn-default"><span class="fa fa-trash-o"></span></button>
                    </td></tr>
                </tfoot>
            </table>
        </div>

        <div id="tab-headers" class="tab-pane fade in">
            <div class="col-md-12">
                <p class="text-muted">{{ lang._('Extra request headers to the backend and response headers to the client. Leave the route empty to apply a header to every route of the site; when choosing a route, pick one of this site.') }}</p>
            </div>
            <table id="grid-headers" class="table table-condensed table-hover table-striped table-responsive" data-editDialog="DialogHeader">
                <thead>
                    <tr>
                        <th data-column-id="uuid" data-type="string" data-identifier="true" data-visible="false">{{ lang._('ID') }}</th>
                        <th data-column-id="route" data-type="string">{{ lang._('Route') }}</th>
                        <th data-column-id="direction" data-width="9em" data-type="string">{{ lang._('Direction') }}</th>
                        <th data-column-id="name" data-type="string">{{ lang._('Name') }}</th>
                        <th data-column-id="value" data-type="string">{{ lang._('Value') }}</th>
                        <th data-column-id="commands" data-width="9em" data-formatter="commands" data-sortable="false">{{ lang._('Commands') }}</th>
                    </tr>
                </thead>
                <tbody></tbody>
                <tfoot>
                    <tr><td></td><td colspan="5">
                        <button data-action="add" type="button" class="btn btn-xs btn-primary"><span class="fa fa-plus"></span></button>
                        <button data-action="deleteSelected" type="button" class="btn btn-xs btn-default"><span class="fa fa-trash-o"></span></button>
                    </td></tr>
                </tfoot>
            </table>
        </div>

        <div id="tab-advanced" class="tab-pane fade in">
            {{ partial("layout_partials/base_form", ['fields': formSiteAdvanced, 'id': 'frm_SiteAdvanced']) }}
            <div class="col-md-12 __mt __mb">
                <button class="btn btn-primary" id="saveSiteAdvanced" type="button"><b>{{ lang._('Save') }}</b></button>
            </div>
        </div>
    </div>
</div>

{{ partial("layout_partials/base_dialog", ['fields': dialogBackend, 'id': 'DialogBackend', 'label': lang._('Edit backend')]) }}
{{ partial("layout_partials/base_dialog", ['fields': dialogRoute, 'id': 'DialogRoute', 'label': lang._('Edit route')]) }}
{{ partial("layout_partials/base_dialog", ['fields': dialogHeader, 'id': 'DialogHeader', 'label': lang._('Edit header')]) }}
