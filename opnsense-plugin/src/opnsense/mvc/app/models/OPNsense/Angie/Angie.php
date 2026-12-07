<?php

namespace OPNsense\Angie;

use OPNsense\Base\BaseModel;
use OPNsense\Base\Messages\Message;
use OPNsense\Firewall\Util;

class Angie extends BaseModel
{
    private static function hasUnsafeChars(string $value): bool
    {
        return (bool)preg_match('/[;\s{}#\r\n"\'`$]/', $value);
    }

    private static function isValidHostname(string $value): bool
    {
        if (strlen($value) < 1 || strlen($value) > 253) {
            return false;
        }
        if (strpos($value, '://') !== false || strpos($value, '/') !== false) {
            return false;
        }
        return filter_var($value, FILTER_VALIDATE_DOMAIN, FILTER_FLAG_HOSTNAME) !== false;
    }

    public function performValidation($validateFullModel = false)
    {
        $messages = parent::performValidation($validateFullModel);

        $listenAddress = trim((string)$this->general->listen_address);
        if ($validateFullModel || $this->general->listen_address->isFieldChanged()) {
            if (self::hasUnsafeChars($listenAddress) || !Util::isIpAddress($listenAddress)) {
                $messages->appendMessage(new Message(
                    gettext('Listen address must be a valid IPv4 or IPv6 address.'),
                    'general.listen_address'
                ));
            }
        }

        $listenPort = (int)(string)$this->general->listen_port;
        if ($validateFullModel || $this->general->listen_port->isFieldChanged()) {
            if ($listenPort < 1 || $listenPort > 65535) {
                $messages->appendMessage(new Message(
                    gettext('Listen port must be between 1 and 65535.'),
                    'general.listen_port'
                ));
            }
        }

        $serverName = trim((string)$this->general->server_name);
        if ($validateFullModel || $this->general->server_name->isFieldChanged()) {
            if (self::hasUnsafeChars($serverName) || !self::isValidHostname($serverName)) {
                $messages->appendMessage(new Message(
                    gettext('Virtual host name must be a valid hostname without protocol or spaces.'),
                    'general.server_name'
                ));
            }
        }

        $backendHost = trim((string)$this->general->backend_host);
        if ($validateFullModel || $this->general->backend_host->isFieldChanged()) {
            if (
                self::hasUnsafeChars($backendHost) ||
                (!Util::isIpAddress($backendHost) && !self::isValidHostname($backendHost))
            ) {
                $messages->appendMessage(new Message(
                    gettext('Backend must be a valid IP address or DNS hostname without scheme or port.'),
                    'general.backend_host'
                ));
            }
        }

        $backendPort = (int)(string)$this->general->backend_port;
        if ($validateFullModel || $this->general->backend_port->isFieldChanged()) {
            if ($backendPort < 1 || $backendPort > 65535) {
                $messages->appendMessage(new Message(
                    gettext('Backend port must be between 1 and 65535.'),
                    'general.backend_port'
                ));
            }
        }

        return $messages;
    }
}
