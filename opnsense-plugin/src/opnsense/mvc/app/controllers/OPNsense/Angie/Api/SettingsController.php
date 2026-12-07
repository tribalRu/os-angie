<?php

namespace OPNsense\Angie\Api;

use OPNsense\Base\ApiMutableModelControllerBase;

/**
 * Settings are stored in config.xml ONLY (Save); the running Angie process is changed
 * exclusively by ServiceController::reconfigureAction (Apply).
 *
 * getAction/setAction are inherited from ApiMutableModelControllerBase: get returns
 * {"angie": {"general": {...}}}, set reads POST "angie[general][...]" and validates before saving.
 * Form field ids must therefore start with "angie." (see forms/general.xml).
 */
class SettingsController extends ApiMutableModelControllerBase
{
    protected static $internalModelName = 'angie';
    protected static $internalModelClass = 'OPNsense\Angie\Angie';
}
