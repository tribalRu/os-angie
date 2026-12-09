<?php

namespace OPNsense\Angie\Api;

use OPNsense\Base\ApiControllerBase;
use OPNsense\Core\Backend;

/**
 * Read-only helpers: nothing here changes the running service or the saved settings.
 */
class ValidateController extends ApiControllerBase
{
    private function run(string $action)
    {
        $backend = new Backend();
        $decoded = json_decode(trim($backend->configdRun($action)), true);
        if (!is_array($decoded)) {
            $this->response->setStatusCode(500, 'Internal Server Error');
            return ['status' => 'error', 'message' => gettext('Invalid response from configd.')];
        }
        if (($decoded['status'] ?? 'error') !== 'ok') {
            $this->response->setStatusCode(422, 'Unprocessable Entity');
        }
        return $decoded;
    }

    private function runPost(string $action)
    {
        if (!$this->request->isPost()) {
            return ['status' => 'error', 'message' => gettext('POST request required')];
        }
        return $this->run($action);
    }

    public function previewAction()
    {
        return $this->runPost('angie preview');
    }

    public function diffAction()
    {
        return $this->runPost('angie diff');
    }

    public function validateAction()
    {
        return $this->runPost('angie validate');
    }

    public function conflictsAction()
    {
        return $this->run('angie conflicts');
    }
}
