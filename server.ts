import express from 'express';
import type { Request, Response } from 'express';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import zlib from 'node:zlib';
import type {
  AngieConfig,
  AngieSystemSnapshot,
  CommandOutputEntry,
  ProbeRequest,
  ProbeResponse,
  ServiceState,
  SimulationFlags,
  SystemProcess,
  ValidationErrors,
} from './src/shared/angieTypes.ts';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const DEFAULT_SAVED_CONFIG: AngieConfig = {
  enabled: false,
  listenAddress: '192.168.1.1',
  listenPort: 8080,
  serverName: 'app.opnsense.local',
  backendHost: '10.10.20.15',
  backendPort: 3001,
};

interface ServerState {
  savedConfig: AngieConfig;
  appliedConfig: AngieConfig | null;
  serviceState: ServiceState;
  simulationFlags: SimulationFlags;
  baseProcesses: SystemProcess[];
  commandHistory: CommandOutputEntry[];
  nextPid: number;
}

function createInitialState(): ServerState {
  const savedConfig: AngieConfig = { ...DEFAULT_SAVED_CONFIG };
  const appliedConfig: AngieConfig | null = null;
  const serviceState: ServiceState = {
    running: false,
    pid: null,
    activeListenAddress: null,
    activeListenPort: null,
    startedAt: null,
    lastReloadAt: null,
    angieVersion: '1.12.4',
    configPath: '/usr/local/etc/angie/os-angie.conf',
    pidFile: '/var/run/os-angie.pid',
    rcScript: '/usr/local/etc/rc.d/os_angie',
  };
  const simulationFlags: SimulationFlags = {
    occupyPort8080: false,
    failCandidateTest: false,
    installed: true,
  };
  const baseProcesses: SystemProcess[] = [
    {
      pid: 1248,
      name: 'lighttpd',
      description: 'OPNsense WebGUI (HTTPS)',
      listenAddress: '0.0.0.0',
      listenPort: 443,
      protected: true,
    },
    {
      pid: 1251,
      name: 'lighttpd',
      description: 'OPNsense WebGUI Redirect (HTTP)',
      listenAddress: '0.0.0.0',
      listenPort: 80,
      protected: true,
    },
    {
      pid: 2894,
      name: 'nginx',
      description: 'os-nginx (separate plugin instance)',
      listenAddress: '0.0.0.0',
      listenPort: 8443,
      protected: true,
    },
  ];
  const commandHistory: CommandOutputEntry[] = [
    {
      id: 'init-1',
      timestamp: new Date().toISOString(),
      action: 'reinstall',
      command: 'pkg add ./angie-1.12.4.pkg && service os_angie status',
      exitCode: 0,
      output: 'angie_enable: NO -> os-angie is not running (no listening port opened).',
    },
  ];

  return {
    savedConfig,
    appliedConfig,
    serviceState,
    simulationFlags,
    baseProcesses,
    commandHistory,
    nextPid: 48210,
  };
}

let state = createInitialState();

function isValidIPv4(value: string): boolean {
  const parts = value.split('.');
  if (parts.length !== 4) return false;
  return parts.every((part) => {
    if (!/^\d{1,3}$/.test(part)) return false;
    if (part.length > 1 && part.startsWith('0')) return false;
    const num = Number(part);
    return num >= 0 && num <= 255;
  });
}

function isValidIPv6(value: string): boolean {
  if (!value.includes(':')) return false;
  return /^[0-9a-fA-F:]+$/.test(value) && value.length >= 2 && value.length <= 39;
}

function isValidHostname(value: string): boolean {
  if (value.length < 1 || value.length > 253) return false;
  if (value.includes('://') || value.includes('/') || value.includes(';')) return false;
  const labels = value.split('.');
  return labels.every(
    (label) =>
      label.length >= 1 &&
      label.length <= 63 &&
      /^[a-zA-Z0-9]([a-zA-Z0-9-]*[a-zA-Z0-9])?$/.test(label),
  );
}

function hasUnsafeConfigChars(value: string): boolean {
  return /[;\s{}#\r\n"'`$]/.test(value);
}

function validateAngieConfig(raw: unknown): {
  valid: boolean;
  config?: AngieConfig;
  errors: ValidationErrors;
} {
  const errors: ValidationErrors = {};
  if (!raw || typeof raw !== 'object') {
    return { valid: false, errors: { listenAddress: 'Invalid payload' } };
  }

  const input = raw as Record<string, unknown>;
  const enabled = Boolean(input.enabled);
  const listenAddress = String(input.listenAddress ?? '').trim();
  const listenPortRaw = Number(input.listenPort);
  const serverName = String(input.serverName ?? '').trim();
  const backendHost = String(input.backendHost ?? '').trim();
  const backendPortRaw = Number(input.backendPort);

  if (!listenAddress) {
    errors.listenAddress = 'Listen address is required';
  } else if (hasUnsafeConfigChars(listenAddress) || (!isValidIPv4(listenAddress) && !isValidIPv6(listenAddress))) {
    errors.listenAddress = 'Must be a valid IPv4 or IPv6 address (e.g. 192.168.1.1 or 127.0.0.1)';
  }

  if (!Number.isInteger(listenPortRaw) || listenPortRaw < 1 || listenPortRaw > 65535) {
    errors.listenPort = 'Listen port must be an integer between 1 and 65535';
  }

  if (!serverName) {
    errors.serverName = 'Virtual host name is required';
  } else if (hasUnsafeConfigChars(serverName) || !isValidHostname(serverName)) {
    errors.serverName = 'Must be a valid DNS hostname without protocol or spaces (e.g. app.opnsense.local)';
  }

  if (!backendHost) {
    errors.backendHost = 'Backend address or DNS name is required';
  } else if (
    hasUnsafeConfigChars(backendHost) ||
    (!isValidIPv4(backendHost) && !isValidIPv6(backendHost) && !isValidHostname(backendHost))
  ) {
    errors.backendHost = 'Must be a valid IP address or DNS hostname without scheme/port';
  }

  if (!Number.isInteger(backendPortRaw) || backendPortRaw < 1 || backendPortRaw > 65535) {
    errors.backendPort = 'Backend port must be an integer between 1 and 65535';
  }

  const valid = Object.keys(errors).length === 0;
  if (!valid) {
    return { valid: false, errors };
  }

  return {
    valid: true,
    errors: {},
    config: {
      enabled,
      listenAddress,
      listenPort: listenPortRaw,
      serverName: serverName.toLowerCase(),
      backendHost,
      backendPort: backendPortRaw,
    },
  };
}

function generateAngieConf(cfg: AngieConfig): string {
  const listenDirective = cfg.listenAddress.includes(':')
    ? `[${cfg.listenAddress}]:${cfg.listenPort}`
    : `${cfg.listenAddress}:${cfg.listenPort}`;

  const upstreamHost = cfg.backendHost.includes(':')
    ? `[${cfg.backendHost}]`
    : cfg.backendHost;

  return `# Managed automatically by OPNsense os-angie plugin
# Target: OPNsense 26.7.10 (FreeBSD:15:amd64) / Angie 1.12.4
# Status: ${cfg.enabled ? 'ENABLED' : 'DISABLED'}

worker_processes  1;
pid               /var/run/os-angie.pid;
error_log         /var/log/angie/os-angie-error.log warn;

events {
    worker_connections  1024;
}

http {
    default_type  application/octet-stream;
    access_log    /var/log/angie/os-angie-access.log;

    server {
        listen       ${listenDirective};
        server_name  ${cfg.serverName};

        location / {
            proxy_pass          http://${upstreamHost}:${cfg.backendPort};
            proxy_http_version  1.1;
            proxy_set_header    Host $host;
            proxy_set_header    X-Real-IP $remote_addr;
            proxy_set_header    X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header    X-Forwarded-Proto $scheme;
        }
    }
}
`;
}

function getAllActiveProcesses(): SystemProcess[] {
  const list: SystemProcess[] = [...state.baseProcesses];
  if (state.simulationFlags.occupyPort8080) {
    list.push({
      pid: 9314,
      name: 'nc',
      description: 'Foreign test listener occupying port 8080',
      listenAddress: '0.0.0.0',
      listenPort: 8080,
      protected: true,
    });
  }
  if (
    state.serviceState.running &&
    state.serviceState.pid !== null &&
    state.serviceState.activeListenAddress &&
    state.serviceState.activeListenPort
  ) {
    list.push({
      pid: state.serviceState.pid,
      name: 'angie',
      description: 'os-angie managed master/worker',
      listenAddress: state.serviceState.activeListenAddress,
      listenPort: state.serviceState.activeListenPort,
      protected: false,
    });
  }
  return list;
}

function findPortConflict(listenAddress: string, listenPort: number): SystemProcess | null {
  const foreignProcesses = getAllActiveProcesses().filter((p) => p.protected);
  for (const proc of foreignProcesses) {
    if (proc.listenPort !== listenPort) continue;
    if (
      proc.listenAddress === '0.0.0.0' ||
      listenAddress === '0.0.0.0' ||
      proc.listenAddress === listenAddress
    ) {
      return proc;
    }
  }
  return null;
}

function configsEqual(a: AngieConfig | null, b: AngieConfig | null): boolean {
  if (!a || !b) return false;
  return (
    a.enabled === b.enabled &&
    a.listenAddress === b.listenAddress &&
    a.listenPort === b.listenPort &&
    a.serverName === b.serverName &&
    a.backendHost === b.backendHost &&
    a.backendPort === b.backendPort
  );
}

function appendHistory(
  action: CommandOutputEntry['action'],
  command: string,
  exitCode: number,
  output: string,
) {
  state.commandHistory.unshift({
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    timestamp: new Date().toISOString(),
    action,
    command,
    exitCode,
    output,
  });
  if (state.commandHistory.length > 30) {
    state.commandHistory = state.commandHistory.slice(0, 30);
  }
}

function buildSnapshot(): AngieSystemSnapshot {
  const hasUnappliedChanges =
    state.appliedConfig === null
      ? state.savedConfig.enabled || !configsEqual(state.savedConfig, DEFAULT_SAVED_CONFIG)
      : !configsEqual(state.savedConfig, state.appliedConfig);

  return {
    savedConfig: { ...state.savedConfig },
    appliedConfig: state.appliedConfig ? { ...state.appliedConfig } : null,
    hasUnappliedChanges,
    serviceState: { ...state.serviceState },
    savedConfPreview: generateAngieConf(state.savedConfig),
    appliedConfPreview: state.appliedConfig ? generateAngieConf(state.appliedConfig) : null,
    systemProcesses: getAllActiveProcesses(),
    simulationFlags: { ...state.simulationFlags },
    commandHistory: [...state.commandHistory],
  };
}

function registerApiRoutes(app: express.Express) {
  app.use(express.json());

  app.get('/api/angie/state', (_req: Request, res: Response) => {
    res.json(buildSnapshot());
  });

  app.post('/api/angie/save', (req: Request, res: Response) => {
    if (!state.simulationFlags.installed) {
      return res.status(409).json({
        error: 'os-angie package is currently uninstalled. Reinstall the package in VM Controls first.',
        snapshot: buildSnapshot(),
      });
    }

    const validation = validateAngieConfig(req.body);
    if (!validation.valid || !validation.config) {
      appendHistory(
        'save',
        'configctl angie validate-draft',
        1,
        `Validation failed: ${Object.values(validation.errors).join('; ')}`,
      );
      return res.status(400).json({
        error: 'Server-side validation failed',
        fieldErrors: validation.errors,
        snapshot: buildSnapshot(),
      });
    }

    state.savedConfig = validation.config;
    appendHistory(
      'save',
      'configctl angie save-config',
      0,
      `Saved draft settings to OPNsense config.xml (enabled=${validation.config.enabled}, listen=${validation.config.listenAddress}:${validation.config.listenPort}, server_name=${validation.config.serverName}, backend=${validation.config.backendHost}:${validation.config.backendPort}). Running Angie process was NOT changed.`,
    );

    return res.json({
      message: 'Settings saved. Click Apply to validate and activate the configuration.',
      snapshot: buildSnapshot(),
    });
  });

  app.post('/api/angie/apply', (_req: Request, res: Response) => {
    if (!state.simulationFlags.installed) {
      return res.status(409).json({
        error: 'os-angie package is currently uninstalled. Reinstall the package in VM Controls first.',
        snapshot: buildSnapshot(),
      });
    }

    const candidate = { ...state.savedConfig };
    const validation = validateAngieConfig(candidate);
    if (!validation.valid) {
      appendHistory(
        'apply',
        'angie -t -c /usr/local/etc/angie/os-angie.conf.candidate',
        1,
        `Candidate validation error: ${Object.values(validation.errors).join('; ')}`,
      );
      return res.status(400).json({
        error: 'Saved settings failed server-side validation. Active configuration unchanged.',
        snapshot: buildSnapshot(),
      });
    }

    // Step 1: Candidate config check (angie -t) BEFORE replacing active config
    if (state.simulationFlags.failCandidateTest) {
      const errMsg =
        'angie: [emerg] invalid directive in /usr/local/etc/angie/os-angie.conf.candidate:24\nangie: configuration file /usr/local/etc/angie/os-angie.conf.candidate test failed';
      appendHistory(
        'apply',
        'angie -t -c /usr/local/etc/angie/os-angie.conf.candidate',
        1,
        `${errMsg}\nActive config and running process were NOT modified.`,
      );
      return res.status(422).json({
        error:
          'Candidate configuration test (angie -t) failed. Previous active configuration remains in place and service was not restarted.',
        detail: errMsg,
        snapshot: buildSnapshot(),
      });
    }

    // Step 2: Handle disabling managed instance
    if (!candidate.enabled) {
      const wasRunning = state.serviceState.running;
      state.appliedConfig = { ...candidate };
      state.serviceState.running = false;
      state.serviceState.pid = null;
      state.serviceState.activeListenAddress = null;
      state.serviceState.activeListenPort = null;

      appendHistory(
        'apply',
        'angie -t && service os_angie stop',
        0,
        wasRunning
          ? 'Stopped managed os-angie instance. Other OPNsense services (lighttpd, os-nginx) untouched.'
          : 'Configuration applied (enabled=false). Managed os-angie instance remains stopped.',
      );

      return res.json({
        message: wasRunning
          ? 'Applied successfully: managed Angie instance stopped.'
          : 'Applied successfully: managed Angie instance is disabled.',
        snapshot: buildSnapshot(),
      });
    }

    // Step 3: Enabled=true -> check port conflicts on start/reload
    const conflict = findPortConflict(candidate.listenAddress, candidate.listenPort);
    if (conflict) {
      const bindErr = `angie: [emerg] bind() to ${candidate.listenAddress}:${candidate.listenPort} failed (48: Address already in use by PID ${conflict.pid} [${conflict.name}])`;
      const actionCmd = state.serviceState.running
        ? 'angie -t && service os_angie reload'
        : 'angie -t && service os_angie start';

      appendHistory(
        'apply',
        actionCmd,
        1,
        `Candidate passed angie -t, but activation failed!\n${bindErr}\nRestored previous active config; foreign process PID ${conflict.pid} (${conflict.name}) was NOT stopped.`,
      );

      return res.status(409).json({
        error: `Port ${candidate.listenAddress}:${candidate.listenPort} is already occupied by ${conflict.name} (PID ${conflict.pid}). Previous active configuration was restored and the foreign process was not stopped.`,
        detail: bindErr,
        snapshot: buildSnapshot(),
      });
    }

    // Step 4: Start or reload cleanly
    const now = new Date().toISOString();
    const wasRunning = state.serviceState.running;
    if (!wasRunning) {
      state.nextPid += 7;
      state.serviceState.running = true;
      state.serviceState.pid = state.nextPid;
      state.serviceState.startedAt = now;
    } else {
      state.serviceState.lastReloadAt = now;
    }

    state.serviceState.activeListenAddress = candidate.listenAddress;
    state.serviceState.activeListenPort = candidate.listenPort;
    state.appliedConfig = { ...candidate };

    appendHistory(
      'apply',
      wasRunning
        ? 'angie -t -c os-angie.conf.candidate && mv os-angie.conf.candidate os-angie.conf && service os_angie reload'
        : 'angie -t -c os-angie.conf.candidate && mv os-angie.conf.candidate os-angie.conf && service os_angie start',
      0,
      wasRunning
        ? `Syntax OK. Reloaded managed Angie (PID ${state.serviceState.pid}) on ${candidate.listenAddress}:${candidate.listenPort} -> ${candidate.backendHost}:${candidate.backendPort}.`
        : `Syntax OK. Started managed Angie (PID ${state.serviceState.pid}) on ${candidate.listenAddress}:${candidate.listenPort} -> ${candidate.backendHost}:${candidate.backendPort}.`,
    );

    return res.json({
      message: wasRunning
        ? `Configuration verified and reloaded (PID ${state.serviceState.pid}).`
        : `Configuration verified and Angie started (PID ${state.serviceState.pid}).`,
      snapshot: buildSnapshot(),
    });
  });

  app.post('/api/angie/probe', (req: Request, res: Response) => {
    const body = (req.body ?? {}) as Partial<ProbeRequest>;
    const address = String(body.address ?? '').trim();
    const port = Number(body.port);
    const hostHeader = String(body.hostHeader ?? '').trim().toLowerCase();
    const reqPath = String(body.path ?? '/').trim() || '/';
    const started = Date.now();

    if (!address || !Number.isInteger(port) || port < 1 || port > 65535) {
      return res.status(400).json({ error: 'Invalid probe target address or port.' });
    }

    const activeProcesses = getAllActiveProcesses();

    // Check managed os-angie first if listening on matching address:port
    const angieProc = activeProcesses.find(
      (p) =>
        p.name === 'angie' &&
        p.listenPort === port &&
        (p.listenAddress === '0.0.0.0' || p.listenAddress === address),
    );

    if (angieProc && state.appliedConfig && state.appliedConfig.enabled) {
      const cfg = state.appliedConfig;
      const hostMatches = hostHeader === cfg.serverName;

      if (!hostMatches) {
        const resp: ProbeResponse = {
          ok: false,
          statusCode: 404,
          statusText: '404 Not Found',
          handledBy: 'os-angie',
          processName: `angie (PID ${angieProc.pid})`,
          responseHeaders: {
            Server: `Angie/${state.serviceState.angieVersion}`,
            'X-Virtual-Host-Expected': cfg.serverName,
          },
          body: `Angie 404: No matching server_name for Host "${hostHeader || '(empty)'}". Expected "${cfg.serverName}".`,
          latencyMs: Math.max(2, Date.now() - started),
        };
        appendHistory(
          'probe',
          `curl -i -H "Host: ${hostHeader}" http://${address}:${port}${reqPath}`,
          0,
          `HTTP 404 from os-angie (Host mismatch: got "${hostHeader}", expected "${cfg.serverName}")`,
        );
        return res.json({ response: resp, snapshot: buildSnapshot() });
      }

      const resp: ProbeResponse = {
        ok: true,
        statusCode: 200,
        statusText: '200 OK',
        handledBy: 'os-angie',
        processName: `angie (PID ${angieProc.pid})`,
        responseHeaders: {
          Server: `Angie/${state.serviceState.angieVersion}`,
          'X-Proxied-Via': `${cfg.listenAddress}:${cfg.listenPort}`,
          'X-Upstream-Target': `${cfg.backendHost}:${cfg.backendPort}`,
          'X-Forwarded-Host': hostHeader,
        },
        body: JSON.stringify(
          {
            service: 'upstream-backend-response',
            backend: `${cfg.backendHost}:${cfg.backendPort}`,
            virtualHost: cfg.serverName,
            receivedHostHeader: hostHeader,
            path: reqPath,
            note: `Proxied cleanly by managed Angie instance (PID ${angieProc.pid})`,
          },
          null,
          2,
        ),
        latencyMs: Math.max(4, Date.now() - started),
      };

      appendHistory(
        'probe',
        `curl -i -H "Host: ${hostHeader}" http://${address}:${port}${reqPath}`,
        0,
        `HTTP 200 OK via os-angie -> ${cfg.backendHost}:${cfg.backendPort} (Host: ${hostHeader})`,
      );
      return res.json({ response: resp, snapshot: buildSnapshot() });
    }

    // Check foreign processes listening on address:port
    const foreignProc = activeProcesses.find(
      (p) =>
        p.protected &&
        p.listenPort === port &&
        (p.listenAddress === '0.0.0.0' || p.listenAddress === address),
    );

    if (foreignProc) {
      const resp: ProbeResponse = {
        ok: false,
        statusCode: 503,
        statusText: `Answered by foreign process (${foreignProc.name})`,
        handledBy: 'foreign-process',
        processName: `${foreignProc.name} (PID ${foreignProc.pid})`,
        responseHeaders: {
          Server: foreignProc.name,
        },
        body: `Port ${address}:${port} is held by ${foreignProc.name} (PID ${foreignProc.pid} — ${foreignProc.description}), NOT os-angie.`,
        latencyMs: Math.max(3, Date.now() - started),
      };
      appendHistory(
        'probe',
        `curl -i -H "Host: ${hostHeader}" http://${address}:${port}${reqPath}`,
        0,
        `Answered by foreign process ${foreignProc.name} (PID ${foreignProc.pid}), not os-angie.`,
      );
      return res.json({ response: resp, snapshot: buildSnapshot() });
    }

    const resp: ProbeResponse = {
      ok: false,
      statusCode: null,
      statusText: 'Connection refused (no listener)',
      handledBy: 'none',
      processName: null,
      responseHeaders: {},
      body: `connect() to ${address}:${port} failed: Connection refused. No process is listening on ${address}:${port}.`,
      latencyMs: Math.max(1, Date.now() - started),
    };
    appendHistory(
      'probe',
      `curl -i -H "Host: ${hostHeader}" http://${address}:${port}${reqPath}`,
      7,
      `curl: (7) Failed to connect to ${address} port ${port}: Connection refused`,
    );
    return res.json({ response: resp, snapshot: buildSnapshot() });
  });

  app.post('/api/angie/vm-action', (req: Request, res: Response) => {
    const action = String((req.body as { action?: string })?.action ?? '');

    if (action === 'toggle-port-8080') {
      state.simulationFlags.occupyPort8080 = !state.simulationFlags.occupyPort8080;
      appendHistory(
        'vm-toggle',
        state.simulationFlags.occupyPort8080 ? 'nc -l 0.0.0.0 8080 &' : 'kill 9314',
        0,
        state.simulationFlags.occupyPort8080
          ? 'Started foreign process nc (PID 9314) listening on 0.0.0.0:8080.'
          : 'Stopped foreign process nc (PID 9314) on port 8080.',
      );
      return res.json({
        message: state.simulationFlags.occupyPort8080
          ? 'Foreign process started on port 8080.'
          : 'Foreign process on port 8080 stopped.',
        snapshot: buildSnapshot(),
      });
    }

    if (action === 'toggle-candidate-fail') {
      state.simulationFlags.failCandidateTest = !state.simulationFlags.failCandidateTest;
      appendHistory(
        'vm-toggle',
        'simulator:toggle-angie-test-failure',
        0,
        state.simulationFlags.failCandidateTest
          ? 'Enabled simulated angie -t candidate validation failure on next Apply.'
          : 'Disabled simulated angie -t candidate validation failure.',
      );
      return res.json({
        message: state.simulationFlags.failCandidateTest
          ? 'Next Apply will fail candidate verification (angie -t).'
          : 'Candidate verification (angie -t) restored to normal.',
        snapshot: buildSnapshot(),
      });
    }

    if (action === 'reboot') {
      if (!state.simulationFlags.installed) {
        return res.status(409).json({
          error: 'Package is uninstalled.',
          snapshot: buildSnapshot(),
        });
      }

      // Per SPEC.md open decision: boot state follows last applied config
      const bootCfg = state.appliedConfig;
      if (bootCfg && bootCfg.enabled) {
        const conflict = findPortConflict(bootCfg.listenAddress, bootCfg.listenPort);
        if (conflict) {
          state.serviceState.running = false;
          state.serviceState.pid = null;
          state.serviceState.activeListenAddress = null;
          state.serviceState.activeListenPort = null;
          appendHistory(
            'reboot',
            'shutdown -r now && service os_angie start',
            1,
            `VM rebooted. Boot start failed: port ${bootCfg.listenAddress}:${bootCfg.listenPort} occupied by ${conflict.name}.`,
          );
          return res.json({
            message: 'VM rebooted. Boot failed to bind occupied port.',
            snapshot: buildSnapshot(),
          });
        }

        state.nextPid += 11;
        state.serviceState.running = true;
        state.serviceState.pid = state.nextPid;
        state.serviceState.activeListenAddress = bootCfg.listenAddress;
        state.serviceState.activeListenPort = bootCfg.listenPort;
        state.serviceState.startedAt = new Date().toISOString();
        appendHistory(
          'reboot',
          'shutdown -r now && service os_angie status',
          0,
          `VM rebooted. Restored state from last applied config: os-angie running (PID ${state.serviceState.pid}) on ${bootCfg.listenAddress}:${bootCfg.listenPort}.`,
        );
      } else {
        state.serviceState.running = false;
        state.serviceState.pid = null;
        state.serviceState.activeListenAddress = null;
        state.serviceState.activeListenPort = null;
        appendHistory(
          'reboot',
          'shutdown -r now && service os_angie status',
          0,
          'VM rebooted. Restored state from last applied config: os-angie remains stopped.',
        );
      }

      return res.json({
        message: 'VM reboot simulated according to last applied configuration.',
        snapshot: buildSnapshot(),
      });
    }

    if (action === 'uninstall') {
      state.simulationFlags.installed = false;
      state.serviceState.running = false;
      state.serviceState.pid = null;
      state.serviceState.activeListenAddress = null;
      state.serviceState.activeListenPort = null;
      appendHistory(
        'uninstall',
        'pkg delete -y os-angie && sockstat -4l',
        0,
        'Uninstalled os-angie. Managed Angie stopped cleanly; lighttpd (80/443) and os-nginx (8443) unchanged.',
      );
      return res.json({
        message: 'os-angie uninstalled. Only the managed Angie instance was stopped.',
        snapshot: buildSnapshot(),
      });
    }

    if (action === 'reinstall' || action === 'reset') {
      state = createInitialState();
      return res.json({
        message: 'Reset to fresh os-angie package installation (service stopped, no open port).',
        snapshot: buildSnapshot(),
      });
    }

    return res.status(400).json({ error: 'Unknown VM action.' });
  });

  app.get('/api/plugin/files', (_req: Request, res: Response) => {
    const files = collectPluginFiles();
    res.json({ files });
  });

  app.get('/api/plugin/download', (_req: Request, res: Response) => {
    const files = collectPluginFiles();
    const tarGz = buildTarGz(
      files.map((f) => ({
        name: `os-angie/${f.path}`,
        content: Buffer.from(f.content, 'utf-8'),
        executable: f.path.endsWith('.py') || f.path.endsWith('.sh') || f.path.includes('/rc.d/'),
      })),
    );
    res.setHeader('Content-Type', 'application/gzip');
    res.setHeader('Content-Disposition', 'attachment; filename="os-angie-opnsense-plugin.tar.gz"');
    res.send(tarGz);
  });
}

function collectPluginFiles(): Array<{ path: string; size: number; content: string }> {
  const rootDir = path.resolve(__dirname, 'opnsense-plugin');
  if (!fs.existsSync(rootDir)) return [];
  const results: Array<{ path: string; size: number; content: string }> = [];

  function walk(currentDir: string) {
    const entries = fs.readdirSync(currentDir, { withFileTypes: true });
    entries.sort((a, b) => a.name.localeCompare(b.name));
    for (const entry of entries) {
      const fullPath = path.join(currentDir, entry.name);
      if (entry.isDirectory()) {
        walk(fullPath);
      } else if (entry.isFile()) {
        const relPath = path.relative(rootDir, fullPath).replace(/\\/g, '/');
        const content = fs.readFileSync(fullPath, 'utf-8');
        results.push({ path: relPath, size: Buffer.byteLength(content, 'utf-8'), content });
      }
    }
  }

  walk(rootDir);
  return results;
}

function buildTarGz(
  entries: Array<{ name: string; content: Buffer; executable: boolean }>,
): Buffer {
  const chunks: Buffer[] = [];
  const nowOctal = Math.floor(Date.now() / 1000).toString(8).padStart(11, '0');

  for (const entry of entries) {
    const header = Buffer.alloc(512, 0);
    const fullName = entry.name;
    let prefix = '';
    let name = fullName;
    if (Buffer.byteLength(fullName, 'utf-8') > 100) {
      const idx = fullName.lastIndexOf('/');
      prefix = fullName.slice(0, idx);
      name = fullName.slice(idx + 1);
    }

    header.write(name.slice(0, 100), 0, 'utf-8');
    header.write(entry.executable ? '0000755\0' : '0000644\0', 100, 'ascii');
    header.write('0000000\0', 108, 'ascii');
    header.write('0000000\0', 116, 'ascii');
    header.write(`${entry.content.length.toString(8).padStart(11, '0')}\0`, 124, 'ascii');
    header.write(`${nowOctal}\0`, 136, 'ascii');
    header.write('        ', 148, 'ascii'); // checksum placeholder
    header.write('0', 156, 'ascii'); // regular file
    header.write('ustar\0', 257, 'ascii');
    header.write('00', 263, 'ascii');
    if (prefix) {
      header.write(prefix.slice(0, 155), 345, 'utf-8');
    }

    let checksum = 0;
    for (let i = 0; i < 512; i++) {
      checksum += header[i];
    }
    header.write(`${checksum.toString(8).padStart(6, '0')}\0 `, 148, 'ascii');

    chunks.push(header);
    chunks.push(entry.content);
    const remainder = entry.content.length % 512;
    if (remainder !== 0) {
      chunks.push(Buffer.alloc(512 - remainder, 0));
    }
  }

  // Two 512-byte zero blocks mark EOF
  chunks.push(Buffer.alloc(1024, 0));
  return zlib.gzipSync(Buffer.concat(chunks));
}

async function startServer() {
  const app = express();
  registerApiRoutes(app);

  const isProd = process.env.NODE_ENV === 'production';
  if (!isProd) {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.resolve(__dirname, 'dist');
    app.use(express.static(distDir));
    app.get('*', (_req: Request, res: Response) => {
      const indexHtml = path.join(distDir, 'index.html');
      if (fs.existsSync(indexHtml)) {
        res.sendFile(indexHtml);
      } else {
        res.status(404).send('Production build not found. Run npm run build first.');
      }
    });
  }

  const port = Number(process.env.PORT ?? 3000);
  app.listen(port, '0.0.0.0', () => {
    console.log(`[os-angie] Server listening on http://0.0.0.0:${port}`);
  });
}

startServer().catch((err) => {
  console.error('Failed to start server:', err);
  process.exit(1);
});
