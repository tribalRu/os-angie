import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Copy,
  Download,
  FileCode2,
  FolderCode,
  Globe,
  HardDrive,
  Languages,
  Play,
  Power,
  RefreshCw,
  RotateCcw,
  Save,
  Send,
  Server,
  Shield,
  Sliders,
  Terminal,
  Trash2,
} from 'lucide-react';
import type {
  AngieConfig,
  AngieSystemSnapshot,
  ProbeResponse,
  ValidationErrors,
} from './shared/angieTypes.ts';
import { translations } from './i18n.ts';
import type { Locale } from './i18n.ts';

type NavTab = 'settings' | 'probe' | 'config' | 'plugin' | 'spec';

interface PluginFile {
  path: string;
  size: number;
  content: string;
}

interface NoticeBanner {
  type: 'success' | 'error' | 'info';
  title: string;
  detail?: string;
}

export default function App() {
  const [locale, setLocale] = useState<Locale>('ru');
  const t = translations[locale];

  const [activeTab, setActiveTab] = useState<NavTab>('settings');
  const [snapshot, setSnapshot] = useState<AngieSystemSnapshot | null>(null);
  const [form, setForm] = useState<AngieConfig>({
    enabled: false,
    listenAddress: '192.168.1.1',
    listenPort: 8080,
    serverName: 'app.opnsense.local',
    backendHost: '10.10.20.15',
    backendPort: 3001,
  });
  const [fieldErrors, setFieldErrors] = useState<ValidationErrors>({});
  const [notice, setNotice] = useState<NoticeBanner | null>(null);
  const [saving, setSaving] = useState(false);
  const [applying, setApplying] = useState(false);
  const [vmBusy, setVmBusy] = useState(false);

  // HTTP Probe state
  const [probeAddress, setProbeAddress] = useState('192.168.1.1');
  const [probePort, setProbePort] = useState(8080);
  const [probeHostHeader, setProbeHostHeader] = useState('app.opnsense.local');
  const [probePath, setProbePath] = useState('/');
  const [probing, setProbing] = useState(false);
  const [probeResult, setProbeResult] = useState<ProbeResponse | null>(null);

  // OPNsense Plugin source browser state
  const [pluginFiles, setPluginFiles] = useState<PluginFile[]>([]);
  const [selectedPluginPath, setSelectedPluginPath] = useState<string>('Makefile');
  const [copiedFile, setCopiedFile] = useState(false);

  const fetchSnapshot = useCallback(async (syncForm = false) => {
    const res = await fetch('/api/angie/state');
    const data = (await res.json()) as AngieSystemSnapshot;
    setSnapshot(data);
    if (syncForm) {
      setForm(data.savedConfig);
      setProbeAddress(data.savedConfig.listenAddress);
      setProbePort(data.savedConfig.listenPort);
      setProbeHostHeader(data.savedConfig.serverName);
    }
  }, []);

  useEffect(() => {
    void fetchSnapshot(true);
    fetch('/api/plugin/files')
      .then((r) => r.json())
      .then((d: { files?: PluginFile[] }) => {
        if (d.files && d.files.length > 0) {
          setPluginFiles(d.files);
          setSelectedPluginPath(d.files[0].path);
        }
      })
      .catch(() => {});
  }, [fetchSnapshot]);

  const formDirtyVsSaved = useMemo(() => {
    if (!snapshot) return false;
    const s = snapshot.savedConfig;
    return (
      form.enabled !== s.enabled ||
      form.listenAddress.trim() !== s.listenAddress ||
      Number(form.listenPort) !== s.listenPort ||
      form.serverName.trim().toLowerCase() !== s.serverName ||
      form.backendHost.trim() !== s.backendHost ||
      Number(form.backendPort) !== s.backendPort
    );
  }, [form, snapshot]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setFieldErrors({});
    setNotice(null);
    try {
      const res = await fetch('/api/angie/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form),
      });
      const data = await res.json();
      if (data.snapshot) {
        setSnapshot(data.snapshot);
      }
      if (!res.ok) {
        setFieldErrors(data.fieldErrors ?? {});
        setNotice({
          type: 'error',
          title: data.error || 'Validation error',
        });
      } else {
        setForm(data.snapshot.savedConfig);
        setNotice({
          type: 'info',
          title: data.message,
        });
      }
    } catch (err) {
      setNotice({
        type: 'error',
        title: err instanceof Error ? err.message : 'Request failed',
      });
    } finally {
      setSaving(false);
    }
  };

  const handleApply = async () => {
    setApplying(true);
    setNotice(null);
    try {
      // If user edited form without saving, remind them or apply saved config per SPEC ("Save без Apply не меняет ответ прокси")
      const res = await fetch('/api/angie/apply', {
        method: 'POST',
      });
      const data = await res.json();
      if (data.snapshot) {
        setSnapshot(data.snapshot);
      }
      if (!res.ok) {
        setNotice({
          type: 'error',
          title: data.error || 'Apply failed',
          detail: data.detail,
        });
      } else {
        setNotice({
          type: 'success',
          title: data.message,
        });
      }
    } catch (err) {
      setNotice({
        type: 'error',
        title: err instanceof Error ? err.message : 'Apply request failed',
      });
    } finally {
      setApplying(false);
    }
  };

  const handleProbe = async (e: React.FormEvent) => {
    e.preventDefault();
    setProbing(true);
    try {
      const res = await fetch('/api/angie/probe', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          address: probeAddress,
          port: Number(probePort),
          hostHeader: probeHostHeader,
          path: probePath,
        }),
      });
      const data = await res.json();
      if (data.snapshot) setSnapshot(data.snapshot);
      if (data.response) {
        setProbeResult(data.response);
      }
    } finally {
      setProbing(false);
    }
  };

  const handleVmAction = async (
    action: 'toggle-port-8080' | 'toggle-candidate-fail' | 'reboot' | 'uninstall' | 'reinstall',
  ) => {
    setVmBusy(true);
    setNotice(null);
    try {
      const res = await fetch('/api/angie/vm-action', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action }),
      });
      const data = await res.json();
      if (data.snapshot) {
        setSnapshot(data.snapshot);
        if (action === 'reinstall') {
          setForm(data.snapshot.savedConfig);
          setProbeAddress(data.snapshot.savedConfig.listenAddress);
          setProbePort(data.snapshot.savedConfig.listenPort);
          setProbeHostHeader(data.snapshot.savedConfig.serverName);
          setProbeResult(null);
          setFieldErrors({});
        }
      }
      setNotice({
        type: res.ok ? 'info' : 'error',
        title: data.message || data.error || 'VM action completed',
      });
    } finally {
      setVmBusy(false);
    }
  };

  if (!snapshot) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#f4f5f7] text-slate-600 text-sm">
        Loading os-angie control plane...
      </div>
    );
  }

  const { savedConfig, appliedConfig, serviceState, simulationFlags } = snapshot;

  return (
    <div className="min-h-screen flex flex-col bg-[#f4f5f7] text-[#1f2937]">
      {/* Top OPNsense-style Header */}
      <header className="h-14 bg-[#1e242b] text-white border-b border-[#11161b] px-4 lg:px-6 flex items-center justify-between shrink-0">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded bg-[#d94e1f] flex items-center justify-center font-bold text-sm tracking-tight shadow-sm">
            OPN
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-semibold text-sm tracking-wide">{t.appTitle}</span>
              <span className="text-xs text-slate-400 hidden sm:inline">/ {t.appSubtitle}</span>
            </div>
            <div className="text-[11px] text-slate-400 font-mono">{t.targetBadge}</div>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {/* Actual Service Quick Indicator (Core feature per SPEC.md) */}
          <div className="hidden md:flex items-center gap-2 px-2.5 py-1 rounded bg-[#2a313a] border border-slate-700 text-xs">
            <span
              className={`w-2 h-2 rounded-full ${
                !simulationFlags.installed
                  ? 'bg-slate-500'
                  : serviceState.running
                    ? 'bg-emerald-400'
                    : 'bg-amber-400'
              }`}
            />
            <span className="text-slate-200 font-medium">
              Angie:{' '}
              {!simulationFlags.installed
                ? t.stateUninstalled
                : serviceState.running
                  ? `${t.stateRunning} (PID ${serviceState.pid})`
                  : t.stateStopped}
            </span>
          </div>

          <button
            type="button"
            onClick={() => setLocale((prev) => (prev === 'ru' ? 'en' : 'ru'))}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded bg-[#2a313a] hover:bg-[#353d48] border border-slate-700 text-xs font-medium text-slate-100 transition-colors cursor-pointer"
          >
            <Languages className="w-3.5 h-3.5 text-[#f97316]" />
            <span>{locale === 'ru' ? 'RU / EN' : 'EN / RU'}</span>
          </button>
        </div>
      </header>

      <div className="flex-1 flex flex-col lg:flex-row">
        {/* OPNsense Sidebar */}
        <aside className="w-full lg:w-64 bg-[#262d35] text-slate-200 border-b lg:border-b-0 lg:border-r border-slate-800 shrink-0">
          <div className="px-4 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400 border-b border-slate-800">
            {t.navServices} &rsaquo; Angie
          </div>
          <nav className="p-2 flex lg:flex-col gap-1 overflow-x-auto">
            <SidebarButton
              active={activeTab === 'settings'}
              onClick={() => setActiveTab('settings')}
              icon={<Sliders className="w-4 h-4" />}
              label={t.navSettings}
              badge={snapshot.hasUnappliedChanges ? '•' : undefined}
            />
            <SidebarButton
              active={activeTab === 'probe'}
              onClick={() => setActiveTab('probe')}
              icon={<Globe className="w-4 h-4" />}
              label={t.navProbe}
            />
            <SidebarButton
              active={activeTab === 'config'}
              onClick={() => setActiveTab('config')}
              icon={<FileCode2 className="w-4 h-4" />}
              label={t.navConfig}
            />
            <SidebarButton
              active={activeTab === 'plugin'}
              onClick={() => setActiveTab('plugin')}
              icon={<FolderCode className="w-4 h-4" />}
              label={t.navPlugin}
            />
            <SidebarButton
              active={activeTab === 'spec'}
              onClick={() => setActiveTab('spec')}
              icon={<HardDrive className="w-4 h-4" />}
              label={t.navBuildSpec}
            />
          </nav>

          {/* Compact Isolated Services Box */}
          <div className="hidden lg:block m-3 mt-6 p-3 rounded bg-[#1e242b] border border-slate-700/80 text-xs space-y-2">
            <div className="font-semibold text-slate-300 flex items-center gap-1.5">
              <Shield className="w-3.5 h-3.5 text-[#f97316]" />
              <span>{locale === 'ru' ? 'Изоляция от системы' : 'Process Isolation'}</span>
            </div>
            <div className="space-y-1 text-[11px] text-slate-400 font-mono">
              <div className="flex justify-between">
                <span>OPNsense WebGUI</span>
                <span className="text-emerald-400">:80 / :443</span>
              </div>
              <div className="flex justify-between">
                <span>os-nginx</span>
                <span className="text-emerald-400">:8443</span>
              </div>
              <div className="flex justify-between">
                <span>os-angie</span>
                <span className={serviceState.running ? 'text-emerald-400' : 'text-slate-500'}>
                  {serviceState.running && serviceState.activeListenPort
                    ? `:${serviceState.activeListenPort}`
                    : 'stopped'}
                </span>
              </div>
            </div>
          </div>
        </aside>

        {/* Main Workspace */}
        <main className="flex-1 p-4 lg:p-6 max-w-6xl w-full mx-auto space-y-5">
          {/* Uninstalled Package Alert */}
          {!simulationFlags.installed && (
            <div className="rounded border border-red-300 bg-red-50 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="flex items-start gap-2.5 text-sm text-red-900">
                <AlertCircle className="w-5 h-5 text-red-600 shrink-0 mt-0.5" />
                <span>{t.uninstalledBanner}</span>
              </div>
              <button
                type="button"
                disabled={vmBusy}
                onClick={() => void handleVmAction('reinstall')}
                className="px-3 py-1.5 rounded bg-red-600 hover:bg-red-700 text-white text-xs font-semibold cursor-pointer shrink-0"
              >
                {t.reinstallBtn}
              </button>
            </div>
          )}

          {/* Three Distinct State Cards (per SPEC.md: Различаются: сохранённые настройки, последняя применённая конфигурация, фактическое состояние службы) */}
          <section className="grid grid-cols-1 md:grid-cols-3 gap-3.5">
            {/* 1. Saved Settings */}
            <div className="bg-white rounded border border-[#dce0e6] p-3.5 shadow-2xs">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  {t.stateSavedTitle}
                </span>
                <span
                  className={`text-[11px] font-medium px-2 py-0.5 rounded ${
                    snapshot.hasUnappliedChanges
                      ? 'bg-amber-100 text-amber-800 border border-amber-200'
                      : 'bg-slate-100 text-slate-700 border border-slate-200'
                  }`}
                >
                  {snapshot.hasUnappliedChanges ? t.stateSyncPending : t.stateSyncMatch}
                </span>
              </div>
              <div className="text-sm font-medium text-slate-900">
                {savedConfig.enabled ? t.stateEnabled : t.stateDisabled}
              </div>
              <div className="mt-1.5 text-xs font-mono text-slate-600 space-y-0.5">
                <div>
                  listen: {savedConfig.listenAddress}:{savedConfig.listenPort}
                </div>
                <div className="truncate">host: {savedConfig.serverName}</div>
                <div className="truncate">
                  backend: {savedConfig.backendHost}:{savedConfig.backendPort}
                </div>
              </div>
            </div>

            {/* 2. Last Applied Configuration */}
            <div className="bg-white rounded border border-[#dce0e6] p-3.5 shadow-2xs">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  {t.stateAppliedTitle}
                </span>
                <span
                  className={`text-[11px] font-medium px-2 py-0.5 rounded ${
                    appliedConfig
                      ? 'bg-blue-50 text-blue-700 border border-blue-200'
                      : 'bg-slate-100 text-slate-600 border border-slate-200'
                  }`}
                >
                  {appliedConfig
                    ? appliedConfig.enabled
                      ? t.stateEnabled
                      : t.stateDisabled
                    : '—'}
                </span>
              </div>
              {appliedConfig ? (
                <>
                  <div className="text-sm font-medium text-slate-900">
                    {appliedConfig.enabled ? t.stateEnabled : t.stateDisabled}
                  </div>
                  <div className="mt-1.5 text-xs font-mono text-slate-600 space-y-0.5">
                    <div>
                      listen: {appliedConfig.listenAddress}:{appliedConfig.listenPort}
                    </div>
                    <div className="truncate">host: {appliedConfig.serverName}</div>
                    <div className="truncate">
                      backend: {appliedConfig.backendHost}:{appliedConfig.backendPort}
                    </div>
                  </div>
                </>
              ) : (
                <div className="text-sm text-slate-500 mt-2">{t.stateNoneApplied}</div>
              )}
            </div>

            {/* 3. Actual Service State */}
            <div className="bg-white rounded border border-[#dce0e6] p-3.5 shadow-2xs">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  {t.stateServiceTitle}
                </span>
                <span
                  className={`text-[11px] font-semibold px-2 py-0.5 rounded inline-flex items-center gap-1 ${
                    !simulationFlags.installed
                      ? 'bg-red-100 text-red-700 border border-red-200'
                      : serviceState.running
                        ? 'bg-emerald-100 text-emerald-800 border border-emerald-200'
                        : 'bg-slate-100 text-slate-700 border border-slate-200'
                  }`}
                >
                  <Power className="w-3 h-3" />
                  {!simulationFlags.installed
                    ? t.stateUninstalled
                    : serviceState.running
                      ? t.stateRunning
                      : t.stateStopped}
                </span>
              </div>
              <div className="text-sm font-medium text-slate-900">
                {serviceState.running && serviceState.activeListenAddress
                  ? `${serviceState.activeListenAddress}:${serviceState.activeListenPort}`
                  : t.stateNotListening}
              </div>
              <div className="mt-1.5 text-xs font-mono text-slate-600 space-y-0.5">
                <div>PID: {serviceState.pid ?? '—'}</div>
                <div>Angie: {serviceState.angieVersion}</div>
                <div className="truncate">{serviceState.rcScript}</div>
              </div>
            </div>
          </section>

          {/* Notice Banner */}
          {notice && (
            <div
              className={`rounded border p-3.5 flex items-start gap-2.5 text-sm ${
                notice.type === 'error'
                  ? 'bg-red-50 border-red-300 text-red-900'
                  : notice.type === 'success'
                    ? 'bg-emerald-50 border-emerald-300 text-emerald-900'
                    : 'bg-amber-50 border-amber-300 text-amber-900'
              }`}
            >
              {notice.type === 'error' ? (
                <AlertCircle className="w-5 h-5 text-red-600 shrink-0 mt-0.5" />
              ) : notice.type === 'success' ? (
                <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0 mt-0.5" />
              ) : (
                <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
              )}
              <div className="space-y-1 flex-1">
                <div className="font-medium">{notice.title}</div>
                {notice.detail && (
                  <pre className="text-xs font-mono bg-black/5 rounded p-2 overflow-x-auto whitespace-pre-wrap">
                    {notice.detail}
                  </pre>
                )}
              </div>
            </div>
          )}

          {/* TAB 1: SETTINGS (MVP) */}
          {activeTab === 'settings' && (
            <div className="space-y-5">
              {/* Unapplied Banner */}
              {snapshot.hasUnappliedChanges && (
                <div className="rounded border border-amber-300 bg-amber-50 px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="text-xs sm:text-sm text-amber-900">
                    <span className="font-semibold">{t.unappliedBannerTitle}: </span>
                    <span>{t.unappliedBannerDesc}</span>
                  </div>
                  <button
                    type="button"
                    disabled={applying || !simulationFlags.installed || formDirtyVsSaved}
                    onClick={() => void handleApply()}
                    className="px-3.5 py-1.5 rounded bg-[#d94e1f] hover:bg-[#c04318] disabled:opacity-50 text-white text-xs font-semibold inline-flex items-center gap-1.5 shrink-0 cursor-pointer"
                  >
                    <Play className="w-3.5 h-3.5" />
                    <span>{applying ? t.btnApplying : t.btnApply}</span>
                  </button>
                </div>
              )}

              <div className="bg-white rounded border border-[#dce0e6] shadow-2xs overflow-hidden">
                <div className="px-5 py-4 border-b border-[#e5e7eb] bg-[#fafbfc]">
                  <h1 className="text-base font-semibold text-slate-900">{t.settingsHeader}</h1>
                  <p className="text-xs text-slate-600 mt-1">{t.settingsSubheader}</p>
                </div>

                <form onSubmit={handleSave} className="p-5 space-y-5">
                  {/* Enable Toggle */}
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-2 md:gap-4 items-start py-2 border-b border-slate-100">
                    <label htmlFor="angie-enabled" className="text-sm font-medium text-slate-700 pt-0.5">
                      {t.fieldEnable}
                    </label>
                    <div className="md:col-span-2 space-y-1">
                      <label className="inline-flex items-center gap-2.5 cursor-pointer select-none">
                        <input
                          id="angie-enabled"
                          type="checkbox"
                          checked={form.enabled}
                          onChange={(e) => setForm({ ...form, enabled: e.target.checked })}
                          className="w-4 h-4 accent-[#d94e1f] rounded border-slate-300"
                        />
                        <span className="text-sm text-slate-800">
                          {form.enabled ? t.stateEnabled : t.stateDisabled}
                        </span>
                      </label>
                      <p className="text-xs text-slate-500">{t.fieldEnableHelp}</p>
                    </div>
                  </div>

                  {/* Listen Address */}
                  <FormRow
                    id="listen-address"
                    label={t.fieldListenAddress}
                    help={t.fieldListenAddressHelp}
                    error={fieldErrors.listenAddress}
                  >
                    <input
                      id="listen-address"
                      type="text"
                      value={form.listenAddress}
                      onChange={(e) => setForm({ ...form, listenAddress: e.target.value })}
                      placeholder="192.168.1.1"
                      className={`w-full max-w-md px-3 py-2 text-sm font-mono rounded border bg-white focus:outline-none focus:ring-2 focus:ring-[#d94e1f]/30 ${
                        fieldErrors.listenAddress ? 'border-red-500' : 'border-slate-300 focus:border-[#d94e1f]'
                      }`}
                    />
                  </FormRow>

                  {/* Listen Port */}
                  <FormRow
                    id="listen-port"
                    label={t.fieldListenPort}
                    help={t.fieldListenPortHelp}
                    error={fieldErrors.listenPort}
                  >
                    <input
                      id="listen-port"
                      type="number"
                      min={1}
                      max={65535}
                      value={form.listenPort}
                      onChange={(e) => setForm({ ...form, listenPort: Number(e.target.value) })}
                      className={`w-36 px-3 py-2 text-sm font-mono rounded border bg-white focus:outline-none focus:ring-2 focus:ring-[#d94e1f]/30 ${
                        fieldErrors.listenPort ? 'border-red-500' : 'border-slate-300 focus:border-[#d94e1f]'
                      }`}
                    />
                  </FormRow>

                  {/* Virtual Host Name */}
                  <FormRow
                    id="server-name"
                    label={t.fieldServerName}
                    help={t.fieldServerNameHelp}
                    error={fieldErrors.serverName}
                  >
                    <input
                      id="server-name"
                      type="text"
                      value={form.serverName}
                      onChange={(e) => setForm({ ...form, serverName: e.target.value })}
                      placeholder="app.opnsense.local"
                      className={`w-full max-w-md px-3 py-2 text-sm font-mono rounded border bg-white focus:outline-none focus:ring-2 focus:ring-[#d94e1f]/30 ${
                        fieldErrors.serverName ? 'border-red-500' : 'border-slate-300 focus:border-[#d94e1f]'
                      }`}
                    />
                  </FormRow>

                  {/* Backend Host */}
                  <FormRow
                    id="backend-host"
                    label={t.fieldBackendHost}
                    help={t.fieldBackendHostHelp}
                    error={fieldErrors.backendHost}
                  >
                    <input
                      id="backend-host"
                      type="text"
                      value={form.backendHost}
                      onChange={(e) => setForm({ ...form, backendHost: e.target.value })}
                      placeholder="10.10.20.15"
                      className={`w-full max-w-md px-3 py-2 text-sm font-mono rounded border bg-white focus:outline-none focus:ring-2 focus:ring-[#d94e1f]/30 ${
                        fieldErrors.backendHost ? 'border-red-500' : 'border-slate-300 focus:border-[#d94e1f]'
                      }`}
                    />
                  </FormRow>

                  {/* Backend Port */}
                  <FormRow
                    id="backend-port"
                    label={t.fieldBackendPort}
                    help={t.fieldBackendPortHelp}
                    error={fieldErrors.backendPort}
                  >
                    <input
                      id="backend-port"
                      type="number"
                      min={1}
                      max={65535}
                      value={form.backendPort}
                      onChange={(e) => setForm({ ...form, backendPort: Number(e.target.value) })}
                      className={`w-36 px-3 py-2 text-sm font-mono rounded border bg-white focus:outline-none focus:ring-2 focus:ring-[#d94e1f]/30 ${
                        fieldErrors.backendPort ? 'border-red-500' : 'border-slate-300 focus:border-[#d94e1f]'
                      }`}
                    />
                  </FormRow>

                  {/* Action Buttons */}
                  <div className="pt-3 border-t border-slate-200 flex flex-wrap items-center justify-between gap-3">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <button
                        type="submit"
                        disabled={saving || !simulationFlags.installed}
                        className="px-4 py-2 rounded bg-slate-800 hover:bg-slate-900 disabled:opacity-50 text-white text-sm font-semibold inline-flex items-center gap-2 cursor-pointer"
                      >
                        <Save className="w-4 h-4" />
                        <span>{saving ? t.btnSaving : t.btnSave}</span>
                      </button>

                      <button
                        type="button"
                        disabled={applying || !simulationFlags.installed || formDirtyVsSaved}
                        onClick={() => void handleApply()}
                        title={
                          formDirtyVsSaved
                            ? locale === 'ru'
                              ? 'Сначала нажмите Save, чтобы сохранить изменения формы'
                              : 'Click Save first to persist form edits before Apply'
                            : undefined
                        }
                        className="px-4 py-2 rounded bg-[#d94e1f] hover:bg-[#c04318] disabled:opacity-50 text-white text-sm font-semibold inline-flex items-center gap-2 cursor-pointer"
                      >
                        <Play className="w-4 h-4" />
                        <span>{applying ? t.btnApplying : t.btnApply}</span>
                      </button>

                      {formDirtyVsSaved && (
                        <button
                          type="button"
                          onClick={() => {
                            setForm(snapshot.savedConfig);
                            setFieldErrors({});
                          }}
                          className="px-3 py-2 rounded border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-medium inline-flex items-center gap-1.5 cursor-pointer"
                        >
                          <RotateCcw className="w-3.5 h-3.5" />
                          <span>{t.btnResetForm}</span>
                        </button>
                      )}
                    </div>

                    {formDirtyVsSaved && (
                      <span className="text-xs text-amber-700 font-medium">
                        {locale === 'ru'
                          ? 'Форма изменена — нажмите Save перед Apply'
                          : 'Unsaved form edits — click Save before Apply'}
                      </span>
                    )}
                  </div>
                </form>
              </div>

              {/* Inline quick probe + VM controls right below Settings for rapid acceptance checking */}
              <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
                <ProbeCard
                  t={t}
                  probeAddress={probeAddress}
                  setProbeAddress={setProbeAddress}
                  probePort={probePort}
                  setProbePort={setProbePort}
                  probeHostHeader={probeHostHeader}
                  setProbeHostHeader={setProbeHostHeader}
                  probePath={probePath}
                  setProbePath={setProbePath}
                  probing={probing}
                  probeResult={probeResult}
                  onSubmit={handleProbe}
                  onFillSaved={() => {
                    setProbeAddress(savedConfig.listenAddress);
                    setProbePort(savedConfig.listenPort);
                    setProbeHostHeader(savedConfig.serverName);
                  }}
                  onFillApplied={() => {
                    if (appliedConfig) {
                      setProbeAddress(appliedConfig.listenAddress);
                      setProbePort(appliedConfig.listenPort);
                      setProbeHostHeader(appliedConfig.serverName);
                    }
                  }}
                  hasApplied={Boolean(appliedConfig)}
                />

                <VmControlsCard
                  t={t}
                  locale={locale}
                  snapshot={snapshot}
                  vmBusy={vmBusy}
                  onAction={handleVmAction}
                />
              </div>
            </div>
          )}

          {/* TAB 2: PROBE & VM SANDBOX */}
          {activeTab === 'probe' && (
            <div className="space-y-5">
              <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
                <ProbeCard
                  t={t}
                  probeAddress={probeAddress}
                  setProbeAddress={setProbeAddress}
                  probePort={probePort}
                  setProbePort={setProbePort}
                  probeHostHeader={probeHostHeader}
                  setProbeHostHeader={setProbeHostHeader}
                  probePath={probePath}
                  setProbePath={setProbePath}
                  probing={probing}
                  probeResult={probeResult}
                  onSubmit={handleProbe}
                  onFillSaved={() => {
                    setProbeAddress(savedConfig.listenAddress);
                    setProbePort(savedConfig.listenPort);
                    setProbeHostHeader(savedConfig.serverName);
                  }}
                  onFillApplied={() => {
                    if (appliedConfig) {
                      setProbeAddress(appliedConfig.listenAddress);
                      setProbePort(appliedConfig.listenPort);
                      setProbeHostHeader(appliedConfig.serverName);
                    }
                  }}
                  hasApplied={Boolean(appliedConfig)}
                />

                <VmControlsCard
                  t={t}
                  locale={locale}
                  snapshot={snapshot}
                  vmBusy={vmBusy}
                  onAction={handleVmAction}
                />
              </div>

              {/* Active Sockets Table */}
              <div className="bg-white rounded border border-[#dce0e6] shadow-2xs overflow-hidden">
                <div className="px-4 py-3 border-b border-[#e5e7eb] bg-[#fafbfc] flex items-center gap-2">
                  <Server className="w-4 h-4 text-[#d94e1f]" />
                  <h2 className="text-sm font-semibold text-slate-900">{t.socketsTitle}</h2>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                      <tr>
                        <th className="px-4 py-2.5 font-semibold">{t.colPid}</th>
                        <th className="px-4 py-2.5 font-semibold">{t.colProcess}</th>
                        <th className="px-4 py-2.5 font-semibold">{t.colListen}</th>
                        <th className="px-4 py-2.5 font-semibold">{t.colDescription}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 font-mono">
                      {snapshot.systemProcesses.map((proc) => (
                        <tr key={`${proc.pid}-${proc.listenPort}`} className="hover:bg-slate-50/80">
                          <td className="px-4 py-2.5 text-slate-700">{proc.pid}</td>
                          <td className="px-4 py-2.5 font-semibold text-slate-900">{proc.name}</td>
                          <td className="px-4 py-2.5 text-slate-700">
                            {proc.listenAddress}:{proc.listenPort}
                          </td>
                          <td className="px-4 py-2.5 font-sans text-slate-600">{proc.description}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* TAB 3: CONFIG & AUDIT */}
          {activeTab === 'config' && (
            <div className="space-y-5">
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                <div className="bg-white rounded border border-[#dce0e6] shadow-2xs overflow-hidden">
                  <div className="px-4 py-3 border-b border-[#e5e7eb] bg-[#fafbfc] flex items-center justify-between">
                    <span className="text-sm font-semibold text-slate-900">{t.confSavedTitle}</span>
                    <span className="text-[11px] font-mono text-slate-500">candidate</span>
                  </div>
                  <pre className="p-4 text-xs font-mono text-slate-800 bg-slate-50 overflow-x-auto leading-relaxed">
                    {snapshot.savedConfPreview}
                  </pre>
                </div>

                <div className="bg-white rounded border border-[#dce0e6] shadow-2xs overflow-hidden">
                  <div className="px-4 py-3 border-b border-[#e5e7eb] bg-[#fafbfc] flex items-center justify-between">
                    <span className="text-sm font-semibold text-slate-900">{t.confAppliedTitle}</span>
                    <span className="text-[11px] font-mono text-slate-500">{serviceState.configPath}</span>
                  </div>
                  {snapshot.appliedConfPreview ? (
                    <pre className="p-4 text-xs font-mono text-slate-800 bg-slate-50 overflow-x-auto leading-relaxed">
                      {snapshot.appliedConfPreview}
                    </pre>
                  ) : (
                    <div className="p-6 text-sm text-slate-500">{t.confNotAppliedYet}</div>
                  )}
                </div>
              </div>

              <div className="bg-white rounded border border-[#dce0e6] shadow-2xs overflow-hidden">
                <div className="px-4 py-3 border-b border-[#e5e7eb] bg-[#fafbfc] flex items-center gap-2">
                  <Terminal className="w-4 h-4 text-[#d94e1f]" />
                  <h2 className="text-sm font-semibold text-slate-900">{t.auditTitle}</h2>
                </div>
                <div className="divide-y divide-slate-100 max-h-96 overflow-y-auto">
                  {snapshot.commandHistory.map((entry) => (
                    <div key={entry.id} className="p-3.5 text-xs space-y-1">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <code className="font-mono font-semibold text-slate-900">$ {entry.command}</code>
                        <div className="flex items-center gap-2">
                          <span
                            className={`px-1.5 py-0.5 rounded font-mono text-[11px] ${
                              entry.exitCode === 0
                                ? 'bg-emerald-100 text-emerald-800'
                                : 'bg-red-100 text-red-800'
                            }`}
                          >
                            exit {entry.exitCode}
                          </span>
                          <span className="text-slate-400 font-mono">
                            {new Date(entry.timestamp).toLocaleTimeString()}
                          </span>
                        </div>
                      </div>
                      <pre className="text-slate-600 font-mono whitespace-pre-wrap">{entry.output}</pre>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* TAB 4: OPNSENSE PLUGIN SOURCE & DOWNLOAD */}
          {activeTab === 'plugin' && (
            <div className="space-y-5">
              <div className="bg-white rounded border border-[#dce0e6] shadow-2xs p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                  <h2 className="text-base font-semibold text-slate-900">{t.pluginTitle}</h2>
                  <p className="text-xs text-slate-600 mt-1">{t.pluginSubtitle}</p>
                </div>
                <a
                  href="/api/plugin/download"
                  download="os-angie-opnsense-plugin.tar.gz"
                  className="px-4 py-2 rounded bg-[#d94e1f] hover:bg-[#c04318] text-white text-xs font-semibold inline-flex items-center gap-2 shrink-0"
                >
                  <Download className="w-4 h-4" />
                  <span>{t.pluginDownload}</span>
                </a>
              </div>

              <div className="bg-white rounded border border-[#dce0e6] shadow-2xs overflow-hidden grid grid-cols-1 lg:grid-cols-3">
                <div className="border-b lg:border-b-0 lg:border-r border-slate-200 bg-slate-50/70">
                  <div className="px-4 py-2.5 border-b border-slate-200 text-xs font-semibold text-slate-700 flex items-center justify-between">
                    <span>{t.pluginFilesLabel}</span>
                    <span className="font-mono text-slate-500">{pluginFiles.length}</span>
                  </div>
                  <div className="max-h-[480px] overflow-y-auto divide-y divide-slate-100">
                    {pluginFiles.map((file) => (
                      <button
                        key={file.path}
                        type="button"
                        onClick={() => {
                          setSelectedPluginPath(file.path);
                          setCopiedFile(false);
                        }}
                        className={`w-full px-3.5 py-2 text-left text-xs font-mono flex items-center justify-between gap-2 cursor-pointer ${
                          selectedPluginPath === file.path
                            ? 'bg-[#d94e1f]/10 text-[#b93d12] font-semibold'
                            : 'text-slate-700 hover:bg-slate-100'
                        }`}
                      >
                        <span className="truncate">{file.path}</span>
                        <span className="text-[10px] text-slate-400 shrink-0">{file.size}B</span>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="lg:col-span-2 flex flex-col min-w-0">
                  {(() => {
                    const activeFile = pluginFiles.find((f) => f.path === selectedPluginPath);
                    return (
                      <>
                        <div className="px-4 py-2.5 border-b border-slate-200 bg-[#fafbfc] flex items-center justify-between gap-2">
                          <code className="text-xs font-mono text-slate-800 truncate">
                            opnsense-plugin/{activeFile?.path ?? ''}
                          </code>
                          {activeFile && (
                            <button
                              type="button"
                              onClick={() => {
                                void navigator.clipboard.writeText(activeFile.content);
                                setCopiedFile(true);
                                setTimeout(() => setCopiedFile(false), 1800);
                              }}
                              className="px-2.5 py-1 rounded border border-slate-300 bg-white hover:bg-slate-50 text-[11px] font-medium text-slate-700 inline-flex items-center gap-1 cursor-pointer shrink-0"
                            >
                              <Copy className="w-3 h-3" />
                              <span>{copiedFile ? t.pluginCopied : t.pluginCopy}</span>
                            </button>
                          )}
                        </div>
                        <pre className="p-4 text-xs font-mono text-slate-800 bg-white overflow-auto max-h-[480px] leading-relaxed">
                          {activeFile?.content ?? ''}
                        </pre>
                      </>
                    );
                  })()}
                </div>
              </div>
            </div>
          )}

          {/* TAB 5: BUILD & SPEC */}
          {activeTab === 'spec' && (
            <div className="space-y-5">
              <div className="bg-amber-50 border border-amber-200 rounded p-4 text-xs sm:text-sm text-amber-900">
                {t.specWebSimNote}
              </div>

              <div className="bg-white rounded border border-[#dce0e6] shadow-2xs p-5 space-y-4">
                <h2 className="text-base font-semibold text-slate-900">{t.specSummaryTitle}</h2>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs text-slate-700">
                  <div className="p-3.5 rounded bg-slate-50 border border-slate-200 space-y-1.5">
                    <div className="font-semibold text-slate-900">
                      {locale === 'ru' ? 'Параметры целевой платформы' : 'Target Platform'}
                    </div>
                    <ul className="space-y-1 font-mono text-slate-600">
                      <li>OPNsense: 26.7.10 (amd64)</li>
                      <li>ABI: FreeBSD:15:amd64</li>
                      <li>Angie: 1.12.4 (www/angie)</li>
                      <li>Ports ref: 26.7.10 (403f083e)</li>
                      <li>Deps: openssl35, pcre2</li>
                    </ul>
                  </div>
                  <div className="p-3.5 rounded bg-slate-50 border border-slate-200 space-y-1.5">
                    <div className="font-semibold text-slate-900">{t.specOutOfScopeTitle}</div>
                    <p className="leading-relaxed text-slate-600">{t.specOutOfScopeText}</p>
                  </div>
                </div>
              </div>

              <div className="bg-white rounded border border-[#dce0e6] shadow-2xs p-5 space-y-3">
                <h2 className="text-base font-semibold text-slate-900">{t.specStage1Title}</h2>
                <p className="text-xs text-slate-600">
                  {locale === 'ru'
                    ? 'Команды проверки пакета из docs/TESTING.md и параметры сборки .github/workflows/build-angie.yml:'
                    : 'Package verification commands from docs/TESTING.md and .github/workflows/build-angie.yml:'}
                </p>
                <pre className="p-3.5 rounded bg-[#1e242b] text-slate-100 text-xs font-mono overflow-x-auto leading-relaxed">
{`# GitHub Actions: build-angie (vmactions/freebsd-vm@v1, FreeBSD 15.0)
DEFAULT_VERSIONS="ssl=openssl35" security_openssl35_SET=LEGACY

# Test OPNsense VM verification:
sha256 angie-*.pkg
pkg info -d -F angie-*.pkg          # openssl35, pcre2
pkg add ./angie-*.pkg
angie -V
service angie status ; sockstat -4l | grep -i angie`}
                </pre>
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}

function SidebarButton({
  active,
  onClick,
  icon,
  label,
  badge,
}: {
  active: boolean;
  onClick: () => void;
  icon: React.ReactNode;
  label: string;
  badge?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`px-3 py-2 rounded text-xs font-medium flex items-center justify-between gap-2 whitespace-nowrap transition-colors cursor-pointer ${
        active
          ? 'bg-[#d94e1f] text-white'
          : 'text-slate-300 hover:bg-[#323b45] hover:text-white'
      }`}
    >
      <span className="flex items-center gap-2">
        {icon}
        <span>{label}</span>
      </span>
      {badge && <span className="text-amber-300 font-bold text-base leading-none">{badge}</span>}
    </button>
  );
}

function FormRow({
  id,
  label,
  help,
  error,
  children,
}: {
  id: string;
  label: string;
  help: string;
  error?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-2 md:gap-4 items-start py-2 border-b border-slate-100 last:border-b-0">
      <label htmlFor={id} className="text-sm font-medium text-slate-700 pt-2">
        {label}
      </label>
      <div className="md:col-span-2 space-y-1">
        {children}
        {error && <p className="text-xs text-red-600 font-medium">{error}</p>}
        <p className="text-xs text-slate-500">{help}</p>
      </div>
    </div>
  );
}

function ProbeCard({
  t,
  probeAddress,
  setProbeAddress,
  probePort,
  setProbePort,
  probeHostHeader,
  setProbeHostHeader,
  probePath,
  setProbePath,
  probing,
  probeResult,
  onSubmit,
  onFillSaved,
  onFillApplied,
  hasApplied,
}: {
  t: (typeof translations)['ru'] | (typeof translations)['en'];
  probeAddress: string;
  setProbeAddress: (v: string) => void;
  probePort: number;
  setProbePort: (v: number) => void;
  probeHostHeader: string;
  setProbeHostHeader: (v: string) => void;
  probePath: string;
  setProbePath: (v: string) => void;
  probing: boolean;
  probeResult: ProbeResponse | null;
  onSubmit: (e: React.FormEvent) => void;
  onFillSaved: () => void;
  onFillApplied: () => void;
  hasApplied: boolean;
}) {
  return (
    <div className="bg-white rounded border border-[#dce0e6] shadow-2xs overflow-hidden flex flex-col">
      <div className="px-4 py-3 border-b border-[#e5e7eb] bg-[#fafbfc] flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-900">{t.probeTitle}</h2>
          <p className="text-xs text-slate-500">{t.probeSubtitle}</p>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={onFillSaved}
            className="px-2 py-1 rounded border border-slate-300 bg-white hover:bg-slate-50 text-[11px] font-medium text-slate-700 cursor-pointer"
          >
            {t.probeFillSaved}
          </button>
          <button
            type="button"
            disabled={!hasApplied}
            onClick={onFillApplied}
            className="px-2 py-1 rounded border border-slate-300 bg-white hover:bg-slate-50 disabled:opacity-40 text-[11px] font-medium text-slate-700 cursor-pointer"
          >
            {t.probeFillApplied}
          </button>
        </div>
      </div>

      <form onSubmit={onSubmit} className="p-4 space-y-3 flex-1">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          <div className="sm:col-span-2">
            <label className="block text-xs font-medium text-slate-600 mb-1">
              {t.probeTargetAddr}
            </label>
            <input
              type="text"
              value={probeAddress}
              onChange={(e) => setProbeAddress(e.target.value)}
              className="w-full px-2.5 py-1.5 text-xs font-mono rounded border border-slate-300"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">{t.probeTargetPort}</label>
            <input
              type="number"
              min={1}
              max={65535}
              value={probePort}
              onChange={(e) => setProbePort(Number(e.target.value))}
              className="w-full px-2.5 py-1.5 text-xs font-mono rounded border border-slate-300"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          <div className="sm:col-span-2">
            <label className="block text-xs font-medium text-slate-600 mb-1">
              {t.probeHostHeader}
            </label>
            <input
              type="text"
              value={probeHostHeader}
              onChange={(e) => setProbeHostHeader(e.target.value)}
              className="w-full px-2.5 py-1.5 text-xs font-mono rounded border border-slate-300"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">{t.probePath}</label>
            <input
              type="text"
              value={probePath}
              onChange={(e) => setProbePath(e.target.value)}
              className="w-full px-2.5 py-1.5 text-xs font-mono rounded border border-slate-300"
            />
          </div>
        </div>

        <button
          type="submit"
          disabled={probing}
          className="px-3.5 py-1.5 rounded bg-slate-800 hover:bg-slate-900 disabled:opacity-50 text-white text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
        >
          <Send className="w-3.5 h-3.5" />
          <span>{t.probeSend}</span>
        </button>

        {probeResult && (
          <div
            className={`mt-3 rounded border p-3 text-xs space-y-2 ${
              probeResult.ok
                ? 'bg-emerald-50 border-emerald-200 text-emerald-950'
                : 'bg-slate-50 border-slate-300 text-slate-800'
            }`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2 font-mono font-semibold">
              <span>{probeResult.statusText}</span>
              <span className="text-[11px] text-slate-500">
                {probeResult.processName ?? 'no process'} • {probeResult.latencyMs}ms
              </span>
            </div>
            {Object.keys(probeResult.responseHeaders).length > 0 && (
              <div className="font-mono text-[11px] text-slate-600 border-t border-black/10 pt-1.5">
                {Object.entries(probeResult.responseHeaders).map(([k, v]) => (
                  <div key={k}>
                    {k}: {v}
                  </div>
                ))}
              </div>
            )}
            <pre className="font-mono text-[11px] bg-white/80 rounded p-2 border border-black/10 overflow-x-auto whitespace-pre-wrap">
              {probeResult.body}
            </pre>
          </div>
        )}
      </form>
    </div>
  );
}

function VmControlsCard({
  t,
  locale,
  snapshot,
  vmBusy,
  onAction,
}: {
  t: (typeof translations)['ru'] | (typeof translations)['en'];
  locale: Locale;
  snapshot: AngieSystemSnapshot;
  vmBusy: boolean;
  onAction: (
    action: 'toggle-port-8080' | 'toggle-candidate-fail' | 'reboot' | 'uninstall' | 'reinstall',
  ) => void;
}) {
  const { simulationFlags } = snapshot;

  return (
    <div className="bg-white rounded border border-[#dce0e6] shadow-2xs overflow-hidden flex flex-col">
      <div className="px-4 py-3 border-b border-[#e5e7eb] bg-[#fafbfc]">
        <h2 className="text-sm font-semibold text-slate-900">{t.vmControlsTitle}</h2>
        <p className="text-xs text-slate-500">
          {locale === 'ru'
            ? 'Воспроизведение сценариев приёмки из SPEC.md (занятый порт, сбой angie -t, перезагрузка, удаление).'
            : 'Reproduce SPEC.md acceptance tests (port conflict, angie -t failure, VM reboot, package removal).'}
        </p>
      </div>

      <div className="p-4 space-y-2.5 text-xs">
        <button
          type="button"
          disabled={vmBusy}
          onClick={() => onAction('toggle-port-8080')}
          className={`w-full px-3 py-2 rounded border text-left font-medium flex items-center justify-between cursor-pointer ${
            simulationFlags.occupyPort8080
              ? 'bg-red-50 border-red-300 text-red-900'
              : 'bg-white border-slate-300 hover:bg-slate-50 text-slate-800'
          }`}
        >
          <span>{simulationFlags.occupyPort8080 ? t.vmPort8080On : t.vmPort8080Off}</span>
          <span className="font-mono text-[11px]">
            {simulationFlags.occupyPort8080 ? 'ACTIVE (:8080)' : 'OFF'}
          </span>
        </button>

        <button
          type="button"
          disabled={vmBusy}
          onClick={() => onAction('toggle-candidate-fail')}
          className={`w-full px-3 py-2 rounded border text-left font-medium flex items-center justify-between cursor-pointer ${
            simulationFlags.failCandidateTest
              ? 'bg-amber-50 border-amber-300 text-amber-900'
              : 'bg-white border-slate-300 hover:bg-slate-50 text-slate-800'
          }`}
        >
          <span>{simulationFlags.failCandidateTest ? t.vmCandFailOn : t.vmCandFailOff}</span>
          <span className="font-mono text-[11px]">
            {simulationFlags.failCandidateTest ? 'FAIL ON APPLY' : 'PASS'}
          </span>
        </button>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-1">
          <button
            type="button"
            disabled={vmBusy || !simulationFlags.installed}
            onClick={() => onAction('reboot')}
            className="px-3 py-2 rounded border border-slate-300 bg-white hover:bg-slate-50 disabled:opacity-40 font-medium text-slate-800 inline-flex items-center justify-center gap-1.5 cursor-pointer"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            <span>{t.vmReboot}</span>
          </button>

          <button
            type="button"
            disabled={vmBusy || !simulationFlags.installed}
            onClick={() => onAction('uninstall')}
            className="px-3 py-2 rounded border border-red-200 bg-red-50 hover:bg-red-100 disabled:opacity-40 font-medium text-red-800 inline-flex items-center justify-center gap-1.5 cursor-pointer"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>{t.vmUninstall}</span>
          </button>

          <button
            type="button"
            disabled={vmBusy}
            onClick={() => onAction('reinstall')}
            className="px-3 py-2 rounded border border-slate-300 bg-slate-100 hover:bg-slate-200 font-medium text-slate-800 inline-flex items-center justify-center gap-1.5 cursor-pointer"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>{t.vmResetAll}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
