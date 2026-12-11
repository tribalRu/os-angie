<script>
    $(document).ready(function () {
        makeGrid('#grid-modules', '/api/angie/module/');

        $('#discoverModules').click(function () {
            ajaxGet('/api/angie/module/discover', {}, function (data) {
                var body = $('#installed-modules tbody').empty();
                $.each((data && data.modules) || [], function (i, m) {
                    var add = $('<button type="button" class="btn btn-xs btn-default">')
                        .append($('<span class="fa fa-plus">')).on('click', function () {
                            ajaxCall('/api/angie/module/add/', {module: {file: m.file, enabled: '1', order: '10'}}, function (res) {
                                var saved = res && res.result === 'saved';
                                window.angieFeedback(saved ? 'info' : 'danger',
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
                    window.angieFeedback('info', '{{ lang._("No dynamic modules are installed.") }}');
                }
            });
        });
    });
</script>

{{ partial('OPNsense/Angie/applybar') }}

<div class="content-box">
    <div class="col-md-12">
        <h3>{{ lang._('Dynamic modules') }}</h3>
        <p class="text-muted">{{ lang._('Modules are installed as packages by the administrator. Here you choose which installed modules Angie loads and in which order.') }}</p>
    </div>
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

{{ partial("layout_partials/base_dialog", ['fields': dialogModule, 'id': 'DialogModule', 'label': lang._('Edit module')]) }}
