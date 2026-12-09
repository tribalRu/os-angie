<?php

namespace OPNsense\Angie\Api;

use OPNsense\Base\ApiMutableModelControllerBase;

/**
 * Standard bootgrid actions for one ArrayField. Subclasses only set the statics below.
 * Optional ?site=<uuid> on search limits the rows to one site.
 */
abstract class GridControllerBase extends ApiMutableModelControllerBase
{
    protected static $internalModelName = 'angie';
    protected static $internalModelClass = 'OPNsense\Angie\Angie';

    protected static $gridPath = null;
    protected static $gridKey = null;
    protected static $gridFields = [];
    protected static $gridSort = null;

    public function searchAction()
    {
        $site = (string)$this->request->get('site', 'string', '');
        $filter = $site === '' || !in_array('site', static::$gridFields, true)
            ? null
            : fn($record) => (string)$record->site === $site;
        return $this->searchBase(static::$gridPath, static::$gridFields, static::$gridSort, $filter);
    }

    public function getAction($uuid = null)
    {
        return $this->getBase(static::$gridKey, static::$gridPath, $uuid);
    }

    public function addAction()
    {
        return $this->addBase(static::$gridKey, static::$gridPath);
    }

    public function setAction($uuid = null)
    {
        return $this->setBase(static::$gridKey, static::$gridPath, $uuid);
    }

    public function delAction($uuid)
    {
        return $this->delBase(static::$gridPath, $uuid);
    }

    public function toggleAction($uuid, $enabled = null)
    {
        return $this->toggleBase(static::$gridPath, $uuid, $enabled);
    }
}
