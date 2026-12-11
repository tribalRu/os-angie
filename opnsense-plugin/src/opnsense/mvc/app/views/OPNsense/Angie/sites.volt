<script>
    $(document).ready(function () {
        /* the site name becomes a link to the site page (DOM only, no HTML strings) */
        function linkNames() {
            var index = $('#grid-sites thead th').filter(function () {
                return $(this).data('column-id') === 'name';
            }).index();
            $('#grid-sites tbody tr').each(function () {
                var id = $(this).data('row-id');
                var cell = $(this).find('td').eq(index);
                if (!id || cell.find('a').length) {
                    return;
                }
                cell.text(cell.text().trim());
                var name = cell.text();
                cell.empty().append($('<a>').attr('href', '/ui/angie/sites/edit/' + encodeURIComponent(id)).text(name));
            });
        }
        makeGrid('#grid-sites', '/api/angie/site/').on('loaded.rs.jquery.bootgrid', linkNames);
    });
</script>

{{ partial('OPNsense/Angie/applybar') }}

<div class="content-box">
    <div class="col-md-12">
        <h3>{{ lang._('Sites') }}</h3>
        <p class="text-muted">{{ lang._('Open a site to edit its backends, routes and headers.') }}</p>
    </div>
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
</div>

{{ partial("layout_partials/base_dialog", ['fields': dialogSite, 'id': 'DialogSite', 'label': lang._('Edit site')]) }}
