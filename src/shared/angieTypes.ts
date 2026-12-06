export interface AngieConfig {
  enabled: boolean;
  listenAddress: string;
  listenPort: number;
  serverName: string;
  backendHost: string;
  backendPort: number;
}

export interface ValidationErrors {
  enabled?: string;
  listenAddress?: string;
  listenPort?: string;
  serverName?: string;
  backendHost?: string;
  backendPort?: string;
}

export interface SystemProcess {
  pid: number;
  name: string;
  description: string;
  listenAddress: string;
  listenPort: number;
  protected: boolean;
}

export interface ServiceState {
  running: boolean;
  pid: number | null;
  activeListenAddress: string | null;
  activeListenPort: number | null;
  startedAt: string | null;
  lastReloadAt: string | null;
  angieVersion: string;
  configPath: string;
  pidFile: string;
  rcScript: string;
}

export interface SimulationFlags {
  occupyPort8080: boolean;
  failCandidateTest: boolean;
  installed: boolean;
}

export interface CommandOutputEntry {
  id: string;
  timestamp: string;
  action: 'save' | 'apply' | 'probe' | 'reboot' | 'uninstall' | 'reinstall' | 'vm-toggle';
  command: string;
  exitCode: number;
  output: string;
}

export interface AngieSystemSnapshot {
  savedConfig: AngieConfig;
  appliedConfig: AngieConfig | null;
  hasUnappliedChanges: boolean;
  serviceState: ServiceState;
  savedConfPreview: string;
  appliedConfPreview: string | null;
  systemProcesses: SystemProcess[];
  simulationFlags: SimulationFlags;
  commandHistory: CommandOutputEntry[];
}

export interface ProbeRequest {
  address: string;
  port: number;
  hostHeader: string;
  path: string;
}

export interface ProbeResponse {
  ok: boolean;
  statusCode: number | null;
  statusText: string;
  handledBy: 'os-angie' | 'foreign-process' | 'none';
  processName: string | null;
  responseHeaders: Record<string, string>;
  body: string;
  latencyMs: number;
}
