<?php

namespace OPNsense\Angie;

use OPNsense\Base\IndexController as BaseIndexController;

/** Sites: the list, and one page per site holding everything that belongs to it. */
class SitesController extends BaseIndexController
{
    public function indexAction()
    {
        $this->view->dialogSite = $this->getForm('dialogSite');
        $this->view->pick('OPNsense/Angie/sites');
    }

    public function editAction($uuid = null)
    {
        if (!preg_match('/^[0-9a-f-]{36}$/i', (string)$uuid)) {
            return $this->response->redirect('/ui/angie/sites');
        }
        $this->view->siteUuid = $uuid;
        $this->view->formSiteGeneral = $this->getForm('formSiteGeneral');
        $this->view->formSiteAdvanced = $this->getForm('formSiteAdvanced');
        $this->view->dialogBackend = $this->getForm('dialogBackend');
        $this->view->dialogRoute = $this->getForm('dialogRoute');
        $this->view->dialogHeader = $this->getForm('dialogHeader');
        $this->view->pick('OPNsense/Angie/sites_edit');
    }
}
