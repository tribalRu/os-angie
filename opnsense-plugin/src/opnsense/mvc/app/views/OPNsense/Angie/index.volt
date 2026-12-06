<script>
    $(document).ready(function() {
        var dataGetMap = { 'frm_GeneralSettings': '/api/angie/settings/get' };

        function refreshStatus() {
            ajaxGet('/api/angie/service/status', {}, function(data) {
                var running = Boolean(data && data.running);
                var serviceBadge = $('#angie-service-state');
                serviceBadge
                    .removeClass('label-success label-danger label-default')
                    .addClass(running ? 'label-success' : 'label-default')
                    .text(running
                        ? '{{ lang._("Running") }} (PID ' + (data.pid || '?') + ')'
                        : '{{ lang._("Stopped") }}');

                $('#angie-active-listen').text(
                    running && data.active_listen ? data.active_listen : '{{ lang._("Not listening") }}'
                );

                if (data && data.applied) {
                    $('#angie-applied-summary').text(
                        (data.applied.enabled ? '{{ lang._("Enabled") }}' : '{{ lang._("Disabled") }}') +
                        ' | ' + data.applied.listen_address + ':' + data.applied.listen_port +
                        ' | Host: ' + data.applied.server_name +
                        ' -> ' + data.applied.backend_host + ':' + data.applied.backend_port
                    );
                } else {
                    $('#angie-applied-summary').text('{{ lang._("Not applied yet") }}');
                }

                if (data && data.saved) {
                    $('#angie-saved-summary').text(
                        (data.saved.enabled ? '{{ lang._("Enabled") }}' : '{{ lang._("Disabled") }}') +
                        ' | ' + data.saved.listen_address + ':' + data.saved.listen_port +
                        ' | Host: ' + data.saved.server_name +
                        ' -> ' + data.saved.backend_host + ':' + data.saved.backend_port
                    );
                }

                if (data && data.unapplied_changes) {
                    $('#angie-unapplied-warning').show();
                } else {
                    $('#angie-unapplied-warning').hide();
                }
            });
        }

        mapDataToFormUI(dataGetMap).done(function() {
            formatTokenizersUI();
            $('.selectpicker').selectpicker('refresh');
            refreshStatus();
        });

        $('#saveAct').click(function() {
            $('#angie-feedback').hide().removeClass('alert-danger alert-success alert-info');
            saveFormToEndpoint('/api/angie/settings/set', 'frm_GeneralSettings', function() {
                $('#angie-feedback')
                    .addClass('alert-info')
                    .text('{{ lang._("Settings saved to config.xml. Running Angie process was not changed. Click Apply to validate and activate.") }}')
                    .show();
                refreshStatus();
            }, false);
        });

        $('#applyAct').click(function() {
            $('#angie-feedback').hide().removeClass('alert-danger alert-success alert-info');
            $('#applyAct_progress').addClass('fa fa-spinner fa-pulse');
            ajaxCall('/api/angie/service/reconfigure', {}, function(data) {
                $('#applyAct_progress').removeClass('fa fa-spinner fa-pulse');
                if (data && data.status === 'ok') {
                    $('#angie-feedback')
                        .addClass('alert-success')
                        .text(data.message || '{{ lang._("Configuration verified and applied.") }}')
                        .show();
                } else {
                    $('#angie-feedback')
                        .addClass('alert-danger')
                        .text((data && data.message) ? data.message : '{{ lang._("Apply failed. Active configuration preserved.") }}')
                        .show();
                }
                refreshStatus();
            }).fail(function(xhr) {
                $('#applyAct_progress').removeClass('fa fa-spinner fa-pulse');
                var msg = '{{ lang._("Apply failed. Active configuration preserved.") }}';
                if (xhr && xhr.responseJSON && xhr.responseJSON.message) {
                    msg = xhr.responseJSON.message;
                }
                $('#angie-feedback').addClass('alert-danger').text(msg).show();
                refreshStatus();
            });
        });
    });
</script>

<div class="content-box __mb">
    <div class="content-box-main">
        <div class="table-responsive">
            <table class="table table-condensed table-striped">
                <tbody>
                    <tr>
                        <td style="width: 240px;"><strong>{{ lang._('Actual Service Status') }}</strong></td>
                        <td>
                            <span id="angie-service-state" class="label label-default">{{ lang._('Checking...') }}</span>
                            &nbsp;
                            <code id="angie-active-listen">-</code>
                        </td>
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
            {{ lang._('Saved settings differ from the active applied configuration. Click Apply to test and activate.') }}
        </div>
        <div id="angie-feedback" class="alert" style="display:none; margin: 10px 15px;"></div>
    </div>
</div>

<div class="content-box">
    {{ partial("layout_partials/base_form", ['fields': generalForm, 'id': 'frm_GeneralSettings']) }}
    <div class="col-md-12 __mt">
        <button class="btn btn-primary" id="saveAct" type="button">
            <b>{{ lang._('Save') }}</b>
        </button>
        <button class="btn btn-default" id="applyAct" type="button">
            <b>{{ lang._('Apply') }}</b> <i id="applyAct_progress"></i>
        </button>
    </div>
</div>
