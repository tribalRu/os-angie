{# Shared strip: port conflicts, unapplied changes, feedback, "What changes" and Apply. #}
<div id="angie-conflicts" class="alert alert-warning" style="display:none;"></div>
<div id="angie-unapplied-warning" class="alert alert-warning" style="display:none;">
    {{ lang._('Saved settings differ from the applied configuration. Use "What changes" to review, then Apply.') }}
</div>
<div id="angie-feedback" class="alert" style="display:none;"></div>
<div class="__mb">
    <button class="btn btn-default" id="diffAct" type="button"><b>{{ lang._('What changes') }}</b></button>
    <button class="btn btn-primary" id="applyAct" type="button"><b>{{ lang._('Apply') }}</b> <i id="applyAct_progress"></i></button>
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

<script>
    (function () {
        window.angieFeedback = function (kind, text) {
            $('#angie-feedback').removeClass('alert-danger alert-success alert-info alert-warning')
                .addClass('alert-' + kind).text(text).show();
        };
        window.angieFailMessage = function (xhr, fallback) {
            return (xhr && xhr.responseJSON && xhr.responseJSON.message) ? xhr.responseJSON.message : fallback;
        };
        function showOutput(title, text) {
            $('#angie-output-title').text(title);
            $('#angie-output-body').text(text);
            $('#angie-output').modal('show');
        }

        /* bootgrid with the standard actions; every reload refreshes the "unapplied" strip */
        window.makeGrid = function (id, base, requestHandler) {
            var options = {responsive: true};
            if (requestHandler) {
                options.requestHandler = requestHandler;
            }
            return $(id).UIBootgrid({
                search: base + 'search/', get: base + 'get/', set: base + 'set/',
                add: base + 'add/', del: base + 'del/', toggle: base + 'toggle/',
                options: options
            }).on('loaded.rs.jquery.bootgrid', function () {
                window.angieRefresh();
            });
        };

        function refreshStatus() {
            ajaxGet('/api/angie/service/status', {}, function (data) {
                $('#angie-unapplied-warning').toggle(Boolean(data && data.unapplied_changes));
                if (window.angieOnStatus) {
                    window.angieOnStatus(data);
                }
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

        window.angieRefresh = function () {
            refreshStatus();
            refreshConflicts();
        };

        $(document).ready(function () {
            $('#applyAct').click(function () {
                $('#angie-feedback').hide();
                $('#applyAct_progress').addClass('fa fa-spinner fa-pulse');
                ajaxCall('/api/angie/service/reconfigure', {}, function (data) {
                    $('#applyAct_progress').removeClass('fa fa-spinner fa-pulse');
                    var ok = data && data.status === 'ok';
                    window.angieFeedback(ok ? 'success' : 'danger',
                        (data && data.message) || (ok ? '{{ lang._("Configuration verified and applied.") }}'
                            : '{{ lang._("Apply failed. Active configuration preserved.") }}'));
                    window.angieRefresh();
                }).fail(function (xhr) {
                    $('#applyAct_progress').removeClass('fa fa-spinner fa-pulse');
                    window.angieFeedback('danger', window.angieFailMessage(xhr, '{{ lang._("Apply failed. Active configuration preserved.") }}'));
                    window.angieRefresh();
                });
            });

            $('#diffAct').click(function () {
                ajaxCall('/api/angie/validate/diff', {}, function (data) {
                    showOutput('{{ lang._("What changes on Apply") }}',
                        data && data.changed ? data.diff : '{{ lang._("No differences: the saved settings produce the running configuration.") }}');
                }).fail(function (xhr) {
                    window.angieFeedback('danger', window.angieFailMessage(xhr, '{{ lang._("Could not compare the configurations.") }}'));
                });
            });

            $('#previewAct').click(function () {
                ajaxCall('/api/angie/validate/preview', {}, function (data) {
                    showOutput('{{ lang._("Generated configuration") }}', (data && data.config) || '');
                }).fail(function (xhr) {
                    window.angieFeedback('danger', window.angieFailMessage(xhr, '{{ lang._("Could not generate the configuration.") }}'));
                });
            });

            $('#validateAct').click(function () {
                ajaxCall('/api/angie/validate/validate', {}, function (data) {
                    if (data && data.ok) {
                        window.angieFeedback('success', '{{ lang._("The saved settings pass the Angie configuration test. Nothing was applied.") }}');
                    } else {
                        window.angieFeedback('danger', ((data && data.summary) || (data && data.message) || '{{ lang._("Configuration test failed.") }}'));
                    }
                }).fail(function (xhr) {
                    window.angieFeedback('danger', window.angieFailMessage(xhr, '{{ lang._("Configuration test failed.") }}'));
                });
            });

            window.angieRefresh();
        });
    })();
</script>
