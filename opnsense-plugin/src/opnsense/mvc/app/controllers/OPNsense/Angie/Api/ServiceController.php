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

    public function startAction()
    {
        if (!$this->request->isPost()) {
            return ['status' => 'error', 'message' => gettext('POST request required')];
        }
        $backend = new Backend();
        $raw = trim($backend->configdRun('angie start'));
        return json_decode($raw, true) ?: ['status' => 'error', 'raw' => $raw];
    }

    public function stopAction()
    {
        if (!$this->request->isPost()) {
            return ['status' => 'error', 'message' => gettext('POST request required')];
        }
        $backend = new Backend();
        $raw = trim($backend->configdRun('angie stop'));
        return json_decode($raw, true) ?: ['status' => 'error', 'raw' => $raw];
    }
}
