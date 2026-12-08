<?php

namespace OPNsense\Angie;

/**
 * Guard for free-form ("extra") directives. Same algorithm and same rules file
 * (angie_lib/guard_rules.json) as the Python guard; shared vectors keep them in step.
 * No OPNsense dependencies, so it can be tested standalone.
 */
class Guard
{
    private const DEFAULT_RULES = '/usr/local/opnsense/scripts/OPNsense/Angie/angie_lib/guard_rules.json';
    private const WS = " \t\r\n";

    private array $rules;

    public function __construct(?string $rulesPath = null)
    {
        $this->rules = json_decode(file_get_contents($rulesPath ?? self::DEFAULT_RULES), true);
    }

    /** @return array [int next, string token, ?string error] */
    private function readToken(string $text, int $i): array
    {
        $n = strlen($text);
        if ($text[$i] === '"' || $text[$i] === "'") {
            $quote = $text[$i];
            $j = $i + 1;
            $chars = '';
            while ($j < $n) {
                if ($text[$j] === '\\' && $j + 1 < $n) {
                    $chars .= $text[$j + 1];
                    $j += 2;
                    continue;
                }
                if ($text[$j] === $quote) {
                    return [$j + 1, $chars, null];
                }
                $chars .= $text[$j];
                $j++;
            }
            return [$n, '', 'unterminated quoted string'];
        }
        $j = $i;
        $chars = '';
        while ($j < $n) {
            $ch = $text[$j];
            if (strpos(self::WS, $ch) !== false || strpos(';{}', $ch) !== false) {
                if ($ch === '{' && $j > $i && $text[$j - 1] === '$') {
                    $end = strpos($text, '}', $j);
                    if ($end === false) {
                        return [$n, '', 'unterminated ${variable}'];
                    }
                    $chars .= substr($text, $j, $end - $j + 1);
                    $j = $end + 1;
                    continue;
                }
                break;
            }
            if ($ch === '\\' && $j + 1 < $n) {
                $chars .= $text[$j + 1];
                $j += 2;
                continue;
            }
            $chars .= $ch;
            $j++;
        }
        return [$j, $chars, null];
    }

    private function checkStatement(array $tokens): array
    {
        $name = $tokens[0];
        if (in_array($name, $this->rules['denied'], true)) {
            return ["directive \"$name\" is not allowed"];
        }
        if (in_array($name, $this->rules['log_directives'], true)) {
            $path = $tokens[1] ?? '';
            if ($name === 'access_log' && $path === 'off') {
                return [];
            }
            $logDir = $this->rules['log_dir'];
            if (strncmp($path, $logDir, strlen($logDir)) !== 0 || in_array('..', explode('/', $path), true)) {
                return ["$name: path must be under $logDir"];
            }
        }
        return [];
    }

    /** @return string[] error messages; empty means accepted */
    public function check(string $text, string $context): array
    {
        if (!in_array($context, $this->rules['contexts'], true)) {
            return ["unknown context: $context"];
        }
        if (strlen($text) > $this->rules['max_length']) {
            return ['text is longer than ' . $this->rules['max_length'] . ' characters'];
        }
        if (preg_match('/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]/', $text)) {
            return ['control characters are not allowed'];
        }
        $errors = [];
        $tokens = [];
        $depth = 0;
        $i = 0;
        $n = strlen($text);
        while ($i < $n) {
            $ch = $text[$i];
            if (strpos(self::WS, $ch) !== false) {
                $i++;
            } elseif ($ch === '#') {
                $end = strpos($text, "\n", $i);
                $i = $end === false ? $n : $end + 1;
            } elseif ($ch === ';') {
                if ($tokens) {
                    $errors = array_merge($errors, $this->checkStatement($tokens));
                    $tokens = [];
                }
                $i++;
            } elseif ($ch === '{') {
                if ($tokens) {
                    $errors = array_merge($errors, $this->checkStatement($tokens));
                    $tokens = [];
                }
                $depth++;
                $i++;
            } elseif ($ch === '}') {
                if ($tokens) {
                    $errors[] = "missing ';' before closing brace";
                    $tokens = [];
                }
                $depth--;
                if ($depth < 0) {
                    $errors[] = 'unbalanced closing brace (text tries to leave its block)';
                    return $errors;
                }
                $i++;
            } else {
                [$i, $token, $error] = $this->readToken($text, $i);
                if ($error !== null) {
                    $errors[] = $error;
                    return $errors;
                }
                $tokens[] = $token;
            }
        }
        if ($tokens) {
            $errors[] = "missing ';' at the end";
        }
        if ($depth !== 0) {
            $errors[] = 'unbalanced braces (block is not closed)';
        }
        return $errors;
    }
}
