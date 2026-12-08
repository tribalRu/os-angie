<?php

namespace OPNsense\Angie\Api;

use OPNsense\Base\ApiControllerBase;
use OPNsense\Core\Backend;

class ServiceController extends ApiControllerBase
{
    public function statusAction()
    {
        $backend = new Backend();
        $raw = trim($backend->configdRun('angie status'));
        $decoded = json_decode($raw, true);
        if (!is_array($decoded)) {
            return [
                'status' => 'error',
                'running' => false,
                'message' => gettext('Unable to query Angie service status.'),
            ];
        }
        return $decoded;
    }

    public function reconfigureAction()
    {
        if (!$this->request->isPost()) {
            return ['status' => 'error', 'message' => gettext('POST request required')];
        }

        $backend = new Backend();
        $raw = trim($backend->configdRun('angie reconfigure'));
        $decoded = json_decode($raw, true);

        if (!is_array($decoded)) {
            $this->response->setStatusCode(500, 'Internal Server Error');
            return [
                'status' => 'error',
                'message' => gettext('Invalid response from configd angie reconfigure.'),
                'raw' => $raw,
            ];
        }

        if (($decoded['status'] ?? 'error') !== 'ok') {
            $this->response->setStatusCode(422, 'Unprocessable Entity');
        }

        return $decoded;
    }

    private function runAction(string $action)
    {
        if (!$this->request->isPost()) {
            return ['status' => 'error', 'message' => gettext('POST request required')];
        }
        $backend = new Backend();
        $raw = trim($backend->configdRun($action));
        $decoded = json_decode($raw, true);
        if (!is_array($decoded)) {
            $this->response->setStatusCode(500, 'Internal Server Error');
            return ['status' => 'error', 'message' => gettext('Invalid response from configd.'), 'raw' => $raw];
        }
        if (($decoded['status'] ?? 'error') !== 'ok') {
            $this->response->setStatusCode(422, 'Unprocessable Entity');
        }
        return $decoded;
    }

    // Runtime-only: starts the LAST APPLIED configuration, never applies saved drafts.
    public function startAction()
    {
        return $this->runAction('angie start');
    }

    // Runtime-only stop of the managed instance; boot state still follows the last Apply.
    public function stopAction()
    {
        return $this->runAction('angie stop');
    }
}
