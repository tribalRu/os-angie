<script>
    $(document).ready(function () {
        mapDataToFormUI({'frm_Settings': '/api/angie/settings/get'}).done(function () {
            formatTokenizersUI();
            $('.selectpicker').selectpicker('refresh');
        });
        $('#saveSettings').click(function () {
            saveFormToEndpoint('/api/angie/settings/set', 'frm_Settings', function () {
                window.angieFeedback('info', '{{ lang._("Settings saved. The running Angie process was not changed. Click Apply to activate.") }}');
                window.angieRefresh();
            }, false);
        });
    });
</script>

{{ partial('OPNsense/Angie/applybar') }}

<div class="content-box">
    <div class="col-md-12"><h3>{{ lang._('Global settings') }}</h3></div>
    {{ partial("layout_partials/base_form", ['fields': settingsForm, 'id': 'frm_Settings']) }}
    <div class="col-md-12 __mt __mb">
        <button class="btn btn-primary" id="saveSettings" type="button"><b>{{ lang._('Save') }}</b></button>
    </div>
</div>
