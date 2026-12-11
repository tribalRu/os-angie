<script>
    window.angieOnStatus = function (data) {
        var running = Boolean(data && data.running);
        $('#angie-service-state')
            .removeClass('label-success label-default')
            .addClass(running ? 'label-success' : 'label-default')
            .text(running ? '{{ lang._("Running") }} (PID ' + (data.pid || '?') + ')' : '{{ lang._("Stopped") }}');
        var listens = (data && data.active_listens) || [];
        $('#angie-active-listen').text(listens.length ? listens.join(', ') : '{{ lang._("Not listening") }}');
        $('#angie-applied-summary').text(summary(data && data.applied, data && data.applied ? data.applied.applied_at : ''));
        $('#angie-saved-summary').text(data && data.saved ? summary(data.saved) : '-');
    };
    function summary(info, label) {
        if (!info) {
            return '{{ lang._("Not applied yet") }}';
        }
        return (info.enabled ? '{{ lang._("Enabled") }}' : '{{ lang._("Disabled") }}') +
            ' | ' + info.sites + ' {{ lang._("site(s)") }}' + (label ? ' | ' + label : '');
    }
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
        <div class="col-md-12">
            {{ partial('OPNsense/Angie/applybar') }}
            <div class="__mb">
                <button class="btn btn-default" id="previewAct" type="button"><b>{{ lang._('Show configuration') }}</b></button>
                <button class="btn btn-default" id="validateAct" type="button"><b>{{ lang._('Validate') }}</b></button>
            </div>
        </div>
    </div>
</div>
