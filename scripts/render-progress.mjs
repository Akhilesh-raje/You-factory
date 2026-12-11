#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import { execFile, spawn } from "node:child_process";
import { promisify } from "node:util";
import { fileURLToPath, pathToFileURL } from "node:url";

const execFileAsync = promisify(execFile);
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_ROOT = path.resolve(__dirname, "..");
const FPS = 24;
const SUB_BLOCKS = ["", "▏", "▎", "▍", "▌", "▋", "▊", "▉"];
const ANSI_RE = /\x1b\[[0-9;]*m/g;

// ---------------------------------------------------------------------------
// CLI Arguments & Formatting Utilities
// ---------------------------------------------------------------------------

export function parseArgs(argv) {
  const opts = {
    once: false,
    verbose: false,
    json: false,
    run: false,
    export4k: false,
    episode: "ep001",
    intervalMs: 2000,
    help: false,
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--once" || a === "-1") opts.once = true;
    else if (a === "--verbose" || a === "-v") opts.verbose = true;
    else if (a === "--json") opts.json = true;
    else if (a === "--run") opts.run = true;
    else if (a === "--4k") opts.export4k = true;
    else if (a === "--episode" && argv[i + 1]) opts.episode = argv[++i];
    else if (a === "--interval" && argv[i + 1]) opts.intervalMs = Math.max(500, Number(argv[++i]) || 2000);
    else if (a === "--help" || a === "-h") opts.help = true;
  }
  return opts;
}

export function printHelp() {
  console.log(
    [
      "Empires of Africa — Production Monitor (read-only)",
      "",
      "Usage: npm run progress [-- options]",
      "       node scripts/render-progress.mjs [options]",
      "",
      "Options:",
      "  (default)       Persistent Claude-style dashboard (2s polling, idle/no-flicker)",
      "  --once, -1      Print a single dashboard snapshot and exit",
      "  --verbose, -v   Include full process tree, Shorts breakdown, and diagnostics",
      "  --json          Output full machine-readable JSON snapshot and exit",
      "  --episode ID    Episode prefix (default: ep001)",
      "  --interval MS   Polling interval in ms (default: 2000, min: 500)",
      "  --run           Run render-ep001 pipeline with exact progress tracking",
      "  --4k            Include 4K NVENC export when used with --run",
      "  --help, -h      Show this help message",
    ].join("\n")
  );
}

export function stripAnsi(s) {
  return String(s).replace(ANSI_RE, "");
}

export function visibleLen(s) {
  return stripAnsi(s).length;
}

export function clipLine(text, maxCols) {
  const limit = Math.max(20, maxCols);
  const raw = String(text);
  if (visibleLen(raw) <= limit) return raw;
  // Walk string preserving ANSI escapes while counting visible chars
  let vis = 0;
  let out = "";
  let i = 0;
  while (i < raw.length && vis < limit - 1) {
    if (raw[i] === "\x1b") {
      const m = raw.slice(i).match(/^\x1b\[[0-9;]*m/);
      if (m) {
        out += m[0];
        i += m[0].length;
        continue;
      }
    }
    out += raw[i];
    vis++;
    i++;
  }
  const hasAnsi = ANSI_RE.test(out);
  return out + "…" + (hasAnsi ? "\x1b[0m" : "");
}

export function padVisible(text, width) {
  const clipped = clipLine(text, width);
  const vLen = visibleLen(clipped);
  return vLen < width ? clipped + " ".repeat(width - vLen) : clipped;
}

export function fmtDuration(sec) {
  if (!Number.isFinite(sec) || sec < 0) return "--";
  const s = Math.round(sec);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const rem = s % 60;
  if (h > 0) return `${h}h ${String(m).padStart(2, "0")}m`;
  if (m > 0) return `${m}m ${String(rem).padStart(2, "0")}s`;
  return `${rem}s`;
}

export function fmtShortDur(sec) {
  if (!Number.isFinite(sec) || sec < 0) return "--";
  const s = Math.round(sec);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (h > 0) return `${h}h${String(m).padStart(2, "0")}m`;
  if (m > 0) return `${m}m`;
  return `${s}s`;
}

export function fmtClock(ms) {
  if (!Number.isFinite(ms)) return "--";
  return new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function renderBar(pct, width = 24, useColor = false) {
  const clamped = Math.max(0, Math.min(100, Number.isFinite(pct) ? pct : 0));
  const exact = (clamped / 100) * width;
  const full = Math.floor(exact);
  const fracIdx = full < width ? Math.floor((exact - full) * 8) : 0;
  const partial = fracIdx > 0 ? SUB_BLOCKS[fracIdx] : "";
  const empty = Math.max(0, width - full - (partial ? 1 : 0));
  const fillStr = "█".repeat(full) + partial;
  const emptyStr = "░".repeat(empty);
  if (useColor) {
    return `\x1b[32m${fillStr}\x1b[90m${emptyStr}\x1b[0m`;
  }
  return `${fillStr}${emptyStr}`;
}

// ---------------------------------------------------------------------------
// Timeline & Actual Render Progress Inspection
// ---------------------------------------------------------------------------

export function loadTimeline(root = DEFAULT_ROOT) {
  const tlPath = path.join(root, "src", "timeline.json");
  if (!fs.existsSync(tlPath)) {
    return { title: "Unknown Episode", totalFrames: 0, scenes: [] };
  }
  const tl = JSON.parse(fs.readFileSync(tlPath, "utf8"));
  let cum = 0;
  const scenes = (tl.scenes || []).map((s, idx) => {
    const frames = Math.round((s.duration || 0) * FPS);
    const startFrame = cum;
    const endFrame = cum + frames;
    cum = endFrame;
    const audioPath = s.audio ? path.join(root, "public", s.audio) : null;
    const audioSize = audioPath && fs.existsSync(audioPath) ? fs.statSync(audioPath).size : 0;
    const allShots = [s, ...(s.shots || [])];
    const mapShots = allShots.filter((sh) => (sh.type || s.type) === "map").length;
    const hasMap = mapShots > 0;
    const mapRatio = allShots.length > 0 ? mapShots / allShots.length : 0;
    return {
      idx: idx + 1,
      type: s.type || allShots[0]?.type || "scene",
      hasMap,
      mapRatio,
      audio: s.audio || null,
      audioSize,
      duration: s.duration || 0,
      frames,
      startFrame,
      endFrame,
    };
  });
  return { title: tl.title || "HistoryVideo", totalFrames: cum, scenes };
}

export function findLatestRemotionTempDir(tempBase = os.tmpdir()) {
  if (!fs.existsSync(tempBase)) return null;
  const entries = fs
    .readdirSync(tempBase, { withFileTypes: true })
    .filter((d) => d.isDirectory() && /^remotion-.*-assets/i.test(d.name))
    .map((d) => {
      const full = path.join(tempBase, d.name);
      const assetsDir = path.join(full, "remotion-assets-dir");
      let latestMs = fs.statSync(full).mtimeMs;
      if (fs.existsSync(assetsDir)) {
        for (const f of fs.readdirSync(assetsDir)) {
          const st = fs.statSync(path.join(assetsDir, f));
          if (st.mtimeMs > latestMs) latestMs = st.mtimeMs;
        }
      }
      return { full, latestMs, birthtimeMs: fs.statSync(full).birthtimeMs };
    })
    .sort((a, b) => b.latestMs - a.latestMs);
  return entries[0] || null;
}

export function readActualRenderProgressSource({ root = DEFAULT_ROOT, episode = "ep001", tempDir = null } = {}) {
  const outDir = path.join(root, "out");
  // 1. Check explicit state JSON written by --run or external wrapper
  const statePath = path.join(outDir, `.${episode}-render-state.json`);
  if (fs.existsSync(statePath)) {
    try {
      const st = JSON.parse(fs.readFileSync(statePath, "utf8"));
      const ageMs = Date.now() - fs.statSync(statePath).mtimeMs;
      if (Number.isFinite(st.renderedFrames) && Number.isFinite(st.totalFrames) && st.totalFrames > 0) {
        return {
          source: "exact (render-state.json)",
          isEstimated: false,
          compositionId: st.compositionId || "HistoryVideo",
          renderedFrames: st.renderedFrames,
          totalFrames: st.totalFrames,
          fpsCurrent: st.fpsCurrent ?? null,
          stage: st.stage || null,
          startedAtMs: st.startedAtMs || null,
          updatedAtMs: fs.statSync(statePath).mtimeMs,
          stale: ageMs > 60000,
        };
      }
    } catch {
      // Ignore malformed state file
    }
  }

  // 2. Check render log files in out/ or root/ if user redirected Remotion stdout
  const logCandidates = [
    path.join(outDir, `${episode}-render.log`),
    path.join(outDir, "render.log"),
    path.join(root, "render.log"),
  ];
  for (const lp of logCandidates) {
    if (!fs.existsSync(lp)) continue;
    try {
      const stat = fs.statSync(lp);
      // Only trust logs modified recently or matching current temp dir
      if (tempDir && stat.mtimeMs + 5000 < tempDir.birthtimeMs) continue;
      const content = fs.readFileSync(lp, "utf8");
      const matches = [...content.matchAll(/Rendered\s+(\d+)\/(\d+)/g)];
      if (matches.length > 0) {
        const last = matches[matches.length - 1];
        return {
          source: `exact (${path.basename(lp)})`,
          isEstimated: false,
          compositionId: "HistoryVideo",
          renderedFrames: Number(last[1]),
          totalFrames: Number(last[2]),
          fpsCurrent: null,
          stage: /Stitching|Encoding|Muxing/i.test(content.slice(-500)) ? "stitching" : "rendering",
          startedAtMs: stat.birthtimeMs,
          updatedAtMs: stat.mtimeMs,
          stale: Date.now() - stat.mtimeMs > 60000,
        };
      }
    } catch {
      // Ignore unreadable log
    }
  }

  return null;
}

export function computeWeightedEta({ timeline, currentFrame, hits, avgFps, recentFps, postRenderSec = 75 }) {
  const remFrames = Math.max(0, timeline.totalFrames - currentFrame);
  if (remFrames === 0) {
    return { pointSec: postRenderSec, lowSec: postRenderSec, highSec: postRenderSec, unstable: false };
  }

  // Calibrate map-scene vs simple-scene speed from observed segment transitions
  const segRates = [];
  const mapRates = [];
  const simpleRates = [];
  for (let i = 1; i < hits.length; i++) {
    const prev = hits[i - 1];
    const curr = hits[i];
    const dt = (curr.mtimeMs - prev.mtimeMs) / 1000;
    const df = curr.scene.startFrame - prev.scene.startFrame;
    if (dt <= 0.5 || df <= 0) continue;
    const rate = df / dt;
    segRates.push(rate);
    // Check whether scenes spanned in this segment contain maps
    let mapFrames = 0;
    for (const sc of timeline.scenes) {
      if (sc.endFrame <= prev.scene.startFrame || sc.startFrame >= curr.scene.startFrame) continue;
      const overlap = Math.min(sc.endFrame, curr.scene.startFrame) - Math.max(sc.startFrame, prev.scene.startFrame);
      if (sc.hasMap) mapFrames += overlap;
    }
    if (mapFrames > df * 0.4) mapRates.push(rate);
    else simpleRates.push(rate);
  }

  const mean = (arr, fallback) => (arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : fallback);
  const fallbackFps = recentFps || avgFps || 4.0;
  const mapFps = Math.max(1.0, mean(mapRates, fallbackFps * 0.8));
  const simpleFps = Math.max(1.0, mean(simpleRates, fallbackFps * 1.15));

  // Sum weighted remaining render time across remaining scenes
  let weightedRenderSec = 0;
  for (const sc of timeline.scenes) {
    if (sc.endFrame <= currentFrame) continue;
    const remInScene = sc.endFrame - Math.max(currentFrame, sc.startFrame);
    const scRate = sc.hasMap ? mapFps : simpleFps;
    weightedRenderSec += remInScene / scRate;
  }

  // Check speed stability over last 6 segments
  const tail = segRates.slice(-6);
  let lowRenderSec = weightedRenderSec;
  let highRenderSec = weightedRenderSec;
  let unstable = false;

  if (tail.length >= 3) {
    const sorted = [...tail].sort((a, b) => a - b);
    const minR = sorted[0];
    const maxR = sorted[sorted.length - 1];
    const tailMean = mean(tail, fallbackFps);
    const variance = tail.reduce((a, r) => a + (r - tailMean) ** 2, 0) / tail.length;
    const cv = tailMean > 0 ? Math.sqrt(variance) / tailMean : 0;
    if (cv > 0.18 || (minR > 0 && maxR / minR > 1.35)) {
      unstable = true;
      const p20 = sorted[Math.max(0, Math.floor(sorted.length * 0.2))];
      const p80 = sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * 0.8))];
      const estLow = remFrames / Math.max(1.0, p80);
      const estHigh = remFrames / Math.max(1.0, p20);
      lowRenderSec = Math.min(weightedRenderSec * 0.92, (weightedRenderSec + estLow) / 2);
      highRenderSec = Math.max(weightedRenderSec * 1.08, (weightedRenderSec + estHigh) / 2);
    }
  }

  return {
    pointSec: weightedRenderSec + postRenderSec,
    lowSec: lowRenderSec + postRenderSec,
    highSec: highRenderSec + postRenderSec,
    unstable,
    mapFps,
    simpleFps,
  };
}

function dirHasFiles(dir) {
  if (!dir || !fs.existsSync(dir)) return false;
  return fs.readdirSync(dir).length > 0;
}

export function inspectMasterRender({
  root = DEFAULT_ROOT,
  episode = "ep001",
  tempBase = os.tmpdir(),
  timeline = null,
  processes = null,
  nowMs = Date.now(),
} = {}) {
  const tl = timeline || loadTimeline(root);
  const outDir = path.join(root, "out");
  const rawMp4 = path.join(outDir, `${episode}.mp4`);
  const finalMp4 = path.join(outDir, `${episode}-final.mp4`);
  const rawExists = fs.existsSync(rawMp4) && fs.statSync(rawMp4).size > 1024;
  const finalExists = fs.existsSync(finalMp4) && fs.statSync(finalMp4).size > 1024;

  const tempDir = findLatestRemotionTempDir(tempBase);
  const assetsDir = tempDir ? path.join(tempDir.full, "remotion-assets-dir") : null;
  const stitchDir = tempDir ? path.join(tempDir.full, "remotion-stitch-temp-dir") : null;
  const audioMixDir = tempDir ? path.join(tempDir.full, "remotion-audio-mixing") : null;

  const sizeMap = new Map();
  for (const s of tl.scenes) {
    if (s.audioSize > 0) sizeMap.set(s.audioSize, s);
  }

  const hits = [];
  if (assetsDir && fs.existsSync(assetsDir)) {
    for (const f of fs.readdirSync(assetsDir)) {
      const st = fs.statSync(path.join(assetsDir, f));
      const sc = sizeMap.get(st.size);
      if (sc) hits.push({ scene: sc, mtimeMs: st.mtimeMs });
    }
    hits.sort((a, b) => a.scene.startFrame - b.scene.startFrame);
  }

  const actualSource = readActualRenderProgressSource({ root, episode, tempDir });
  const masterJobs = (processes?.jobs || []).filter((j) => j.kind === "master_render");
  const masterProcRunning = masterJobs.length > 0;
  const fullProcVisibility = processes?.access === "full";

  const startMs = actualSource?.startedAtMs || hits[0]?.mtimeMs || tempDir?.birthtimeMs || nowMs;
  const elapsedSec = Math.max(0, (nowMs - startMs) / 1000);

  // Completed output on disk
  if (rawExists || finalExists) {
    const target = finalExists ? finalMp4 : rawMp4;
    const sizeMb = fs.statSync(target).size / (1024 * 1024);
    const totalFrames = actualSource?.totalFrames || tl.totalFrames;
    const avgFps = elapsedSec > 1 ? totalFrames / elapsedSec : 0;
    return {
      compositionId: "HistoryVideo",
      status: "completed",
      source: actualSource?.source || "output-file",
      isEstimated: false,
      totalFrames,
      renderedFrames: totalFrames,
      pct: 100,
      currentScene: tl.scenes[tl.scenes.length - 1] || null,
      totalScenes: tl.scenes.length,
      fpsCurrent: 0,
      fpsAvg: avgFps,
      fpsRecent: 0,
      elapsedSec,
      eta: { pointSec: 0, lowSec: 0, highSec: 0, unstable: false },
      completionTimeMs: fs.statSync(target).mtimeMs,
      outputSizeMb: sizeMb,
      processRunning: masterProcRunning,
      lastCheckpointMs: fs.statSync(target).mtimeMs,
      tempDir: tempDir?.full || null,
    };
  }

  // Exact progress source available (state file or render log)
  if (actualSource && !actualSource.stale) {
    const totalFrames = actualSource.totalFrames || tl.totalFrames;
    const renderedFrames = Math.min(totalFrames, actualSource.renderedFrames);
    const pct = totalFrames > 0 ? (renderedFrames / totalFrames) * 100 : 0;
    const scene = tl.scenes.find((s) => renderedFrames >= s.startFrame && renderedFrames < s.endFrame) ||
      tl.scenes[tl.scenes.length - 1] ||
      null;
    const avgFps = elapsedSec > 1 && renderedFrames > 0 ? renderedFrames / elapsedSec : 0;
    const recentFps = actualSource.fpsCurrent || avgFps;
    const eta = computeWeightedEta({
      timeline: tl,
      currentFrame: renderedFrames,
      hits,
      avgFps,
      recentFps,
    });
    const interrupted = fullProcVisibility && !masterProcRunning && actualSource.stage !== "stitching";
    return {
      compositionId: actualSource.compositionId,
      status: interrupted ? "failed" : actualSource.stage === "stitching" ? "stitching" : "running",
      source: actualSource.source,
      isEstimated: false,
      totalFrames,
      renderedFrames,
      pct,
      currentScene: scene,
      totalScenes: tl.scenes.length,
      fpsCurrent: recentFps,
      fpsAvg: avgFps,
      fpsRecent: recentFps,
      elapsedSec,
      eta,
      completionTimeMs: nowMs + eta.pointSec * 1000,
      outputSizeMb: null,
      processRunning: masterProcRunning,
      lastCheckpointMs: actualSource.updatedAtMs,
      tempDir: tempDir?.full || null,
    };
  }

  // No render started or no artifacts yet
  if (!tempDir || hits.length === 0) {
    const status = masterProcRunning ? "running" : "pending";
    return {
      compositionId: "HistoryVideo",
      status,
      source: masterProcRunning ? "process-only (starting)" : "none",
      isEstimated: true,
      totalFrames: tl.totalFrames,
      renderedFrames: 0,
      pct: 0,
      currentScene: null,
      totalScenes: tl.scenes.length,
      fpsCurrent: 0,
      fpsAvg: 0,
      fpsRecent: 0,
      elapsedSec: 0,
      eta: { pointSec: null, lowSec: null, highSec: null, unstable: false },
      completionTimeMs: null,
      outputSizeMb: null,
      processRunning: masterProcRunning,
      lastCheckpointMs: null,
      tempDir: tempDir?.full || null,
    };
  }

  // Fallback: Remotion asset-checkpoint estimation (explicitly flagged as estimated)
  const last = hits[hits.length - 1];
  const anchorElapsed = Math.max(1, (last.mtimeMs - startMs) / 1000);
  const avgFps = last.scene.startFrame > 0 ? last.scene.startFrame / anchorElapsed : 4.2;

  let recentFps = avgFps;
  if (hits.length >= 2) {
    const prev = hits[Math.max(0, hits.length - 5)];
    const dt = (last.mtimeMs - prev.mtimeMs) / 1000;
    const df = last.scene.startFrame - prev.scene.startFrame;
    if (dt > 1 && df > 0) recentFps = df / dt;
  }

  let capFrame = tl.totalFrames - 1;
  for (let i = last.scene.idx; i < tl.scenes.length; i++) {
    if (tl.scenes[i].audioSize > 0) {
      capFrame = tl.scenes[i].startFrame - 1;
      break;
    }
  }

  const isStitching = dirHasFiles(stitchDir) || dirHasFiles(audioMixDir);
  const sinceLastSec = Math.max(0, (nowMs - last.mtimeMs) / 1000);
  const currentSceneRate = last.scene.hasMap ? Math.min(recentFps, avgFps) : recentFps;
  const estFrame = isStitching
    ? tl.totalFrames
    : Math.min(capFrame, last.scene.startFrame + Math.round(sinceLastSec * currentSceneRate));

  const pct = tl.totalFrames > 0 ? (estFrame / tl.totalFrames) * 100 : 0;
  const eta = isStitching
    ? { pointSec: 90, lowSec: 60, highSec: 120, unstable: false }
    : computeWeightedEta({
        timeline: tl,
        currentFrame: estFrame,
        hits,
        avgFps,
        recentFps,
      });

  // Process disappearance check: only declare interrupted if we have FULL Win32 process visibility
  // and no master render process is running AND output MP4 is missing.
  const interrupted = fullProcVisibility && !masterProcRunning;

  return {
    compositionId: "HistoryVideo",
    status: interrupted ? "failed" : isStitching ? "stitching" : "running",
    source: "estimated (asset-checkpoint + scene-weighted)",
    isEstimated: true,
    totalFrames: tl.totalFrames,
    renderedFrames: estFrame,
    pct,
    currentScene: last.scene,
    totalScenes: tl.scenes.length,
    fpsCurrent: currentSceneRate,
    fpsAvg: avgFps,
    fpsRecent: recentFps,
    elapsedSec,
    eta,
    completionTimeMs: eta.pointSec !== null ? nowMs + eta.pointSec * 1000 : null,
    outputSizeMb: null,
    processRunning: masterProcRunning,
    lastCheckpointMs: last.mtimeMs,
    tempDir: tempDir.full,
  };
}

// ---------------------------------------------------------------------------
// Process Tree Detection & Parent-Child Deduplication
// ---------------------------------------------------------------------------

export function classifyCommandLine(name, cmdLine) {
  const n = (name || "").toLowerCase();
  const c = (cmdLine || "").toLowerCase();
  if (!c) {
    if (n.includes("chrome")) return "browser_worker";
    if (n.includes("ffmpeg")) return "ffmpeg_worker";
    return "other";
  }
  if (/3840:2160|4k-final/.test(c)) return "export_4k";
  if (/finalize\.(ps1|sh)|loudnorm/.test(c)) return "audio_norm";
  if (/shrink\.(ps1|sh)|h264_nvenc/.test(c)) return "h264_compress";
  if (/remotion.*still.*thumbnail|mapthumb|thumbnail/.test(c)) return "thumbnail";
  if (/vshort|vshorts|short\b/.test(c)) return "shorts_render";
  if (/remotion.*render.*historyvideo|render-ep001|historyvideo/.test(c)) return "master_render";
  if (/ffprobe|frames\.ts/.test(c)) return "inspection";
  if (/chrome-headless-shell/.test(c)) return "browser_worker";
  if (/ffmpeg/.test(c)) return "ffmpeg_worker";
  return "other";
}

export function deduplicateProcessTree(rawProcesses) {
  const byPid = new Map();
  for (const p of rawProcesses) {
    if (!p || !Number.isFinite(Number(p.ProcessId))) continue;
    const pid = Number(p.ProcessId);
    const ppid = Number(p.ParentProcessId) || 0;
    const name = String(p.Name || "");
    const cmd = String(p.CommandLine || "");
    // Exclude our own monitor script!
    if (/render-progress\.mjs/i.test(cmd)) continue;
    byPid.set(pid, { pid, ppid, name, cmd, kind: classifyCommandLine(name, cmd) });
  }

  // Keep only pipeline-relevant processes or their children
  const relevant = new Map();
  for (const [pid, proc] of byPid) {
    if (proc.kind !== "other" || /remotion|ffmpeg|ffprobe|chrome-headless-shell/i.test(proc.name + " " + proc.cmd)) {
      relevant.set(pid, proc);
    }
  }

  // Group into root jobs by walking parent pointers within relevant processes
  const jobsMap = new Map();
  for (const proc of relevant.values()) {
    let root = proc;
    const visited = new Set([proc.pid]);
    while (relevant.has(root.ppid) && !visited.has(root.ppid)) {
      const parent = relevant.get(root.ppid);
      visited.add(parent.pid);
      root = parent;
    }

    // Determine semantic kind of the whole tree (prefer explicit job kind over generic worker/shell)
    if (!jobsMap.has(root.pid)) {
      jobsMap.set(root.pid, {
        rootPid: root.pid,
        rootName: root.name,
        cmd: root.cmd,
        kind: root.kind,
        pids: new Set([root.pid]),
        childWorkers: { chromium: 0, ffmpeg: 0, other: 0 },
        usesNvenc: /h264_nvenc/i.test(root.cmd),
        usesAngleGpu: /--gl=angle/i.test(root.cmd),
      });
    }
    const job = jobsMap.get(root.pid);
    job.pids.add(proc.pid);
    if (proc.kind !== "browser_worker" && proc.kind !== "ffmpeg_worker" && proc.kind !== "other") {
      if (job.kind === "other" || job.kind === "browser_worker" || job.kind === "ffmpeg_worker") {
        job.kind = proc.kind;
        if (proc.cmd) job.cmd = proc.cmd;
      }
    }
    if (/h264_nvenc/i.test(proc.cmd)) job.usesNvenc = true;
    if (/--gl=angle/i.test(proc.cmd)) job.usesAngleGpu = true;
    if (proc.pid !== root.pid) {
      if (/chrome/i.test(proc.name)) job.childWorkers.chromium++;
      else if (/ffmpeg|ffprobe/i.test(proc.name)) job.childWorkers.ffmpeg++;
      else job.childWorkers.other++;
    }
  }

  const jobs = [...jobsMap.values()]
    .filter((j) => j.kind !== "other")
    .map((j) => ({
      ...j,
      processCount: j.pids.size,
      pids: [...j.pids],
    }));

  return { jobs, totalRelevantProcesses: relevant.size };
}

export async function detectPipelineProcesses() {
  // Query Win32_Process via PowerShell (works on standard Windows host; falls back in restricted sandbox)
  const psScript =
    "Get-CimInstance Win32_Process -Filter \"Name LIKE 'node%' OR Name LIKE 'ffmpeg%' OR Name LIKE 'ffprobe%' OR Name LIKE 'chrome%' OR Name LIKE 'powershell%' OR Name LIKE 'pwsh%' OR Name LIKE 'python%'\" | Select-Object ProcessId,ParentProcessId,Name,CommandLine | ConvertTo-Json -Compress";
  try {
    const { stdout } = await execFileAsync("powershell", ["-NoProfile", "-Command", psScript], {
      timeout: 2500,
      windowsHide: true,
      maxBuffer: 4 * 1024 * 1024,
    });
    const trimmed = stdout.trim();
    if (!trimmed) return { access: "full", jobs: [], totalRelevantProcesses: 0 };
    const parsed = JSON.parse(trimmed);
    const list = Array.isArray(parsed) ? parsed : [parsed];
    const deduped = deduplicateProcessTree(list);
    return { access: "full", ...deduped };
  } catch {
    // Fallback when CIM/WMI is blocked (e.g., restricted sandbox)
    try {
      const { stdout } = await execFileAsync(
        "powershell",
        ["-NoProfile", "-Command", "Get-Process | Select-Object Id,ProcessName | ConvertTo-Json -Compress"],
        { timeout: 1500, windowsHide: true }
      );
      const parsed = JSON.parse(stdout.trim() || "[]");
      const list = (Array.isArray(parsed) ? parsed : [parsed]).map((p) => ({
        ProcessId: p.Id,
        ParentProcessId: 0,
        Name: p.ProcessName,
        CommandLine: "",
      }));
      const deduped = deduplicateProcessTree(list);
      return { access: "restricted", ...deduped };
    } catch {
      return { access: "unavailable", jobs: [], totalRelevantProcesses: 0 };
    }
  }
}

// ---------------------------------------------------------------------------
// Hardware Monitoring (NVIDIA GTX 1650 + CPU + RAM + Disk)
// ---------------------------------------------------------------------------

let prevCpuSnap = null;

function snapCpu() {
  const cpus = os.cpus();
  let idle = 0;
  let total = 0;
  for (const c of cpus) {
    idle += c.times.idle;
    total += c.times.user + c.times.nice + c.times.sys + c.times.idle + c.times.irq;
  }
  return { idle, total, count: cpus.length, model: (cpus[0]?.model || "CPU").trim() };
}

export async function measureCpuPct() {
  const s1 = prevCpuSnap || snapCpu();
  if (!prevCpuSnap) {
    await new Promise((r) => setTimeout(r, 120));
  }
  const s2 = snapCpu();
  prevCpuSnap = s2;
  const dTotal = s2.total - s1.total;
  const dIdle = s2.idle - s1.idle;
  const pct = dTotal > 0 ? Math.max(0, Math.min(100, ((dTotal - dIdle) / dTotal) * 100)) : 0;
  return { pct, cores: s2.count, model: s2.model };
}

export async function inspectNvidiaGpu() {
  try {
    const { stdout } = await execFileAsync(
      "nvidia-smi",
      [
        "--query-gpu=name,utilization.gpu,utilization.memory,utilization.encoder,memory.used,memory.total,temperature.gpu",
        "--format=csv,noheader,nounits",
      ],
      { timeout: 1800, windowsHide: true }
    );
    const line = stdout.trim().split(/\r?\n/)[0];
    if (!line) return { available: false };
    const parts = line.split(",").map((x) => x.trim());
    const num = (v) => {
      const n = Number(v);
      return Number.isFinite(n) ? n : null;
    };

    let activeProcesses = [];
    try {
      const { stdout: appOut } = await execFileAsync(
        "nvidia-smi",
        ["--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader,nounits"],
        { timeout: 1200, windowsHide: true }
      );
      activeProcesses = appOut
        .trim()
        .split(/\r?\n/)
        .filter((l) => l.trim() && !/no running/i.test(l))
        .map((l) => {
          const [pid, pname, mem] = l.split(",").map((x) => x.trim());
          return { pid: Number(pid) || 0, name: pname || "unknown", vramMiB: num(mem) };
        });
    } catch {
      // Optional query
    }

    return {
      available: true,
      name: parts[0] || "NVIDIA GPU",
      gpuUtilPct: num(parts[1]),
      memCtrlPct: num(parts[2]),
      encoderUtilPct: num(parts[3]),
      vramUsedMiB: num(parts[4]),
      vramTotalMiB: num(parts[5]),
      tempC: num(parts[6]),
      activeProcesses,
    };
  } catch {
    return { available: false };
  }
}

export function checkChromiumGpuDiagnostic(root = DEFAULT_ROOT) {
  const logPath = path.join(
    root,
    "node_modules",
    ".remotion",
    "chrome-headless-shell",
    "win64",
    "chrome-headless-shell-win64",
    "debug.log"
  );
  if (!fs.existsSync(logPath)) return null;
  try {
    const tail = fs.readFileSync(logPath, "utf8").slice(-2000);
    if (/AMD VideoProcessorGetOutputExtension failed/i.test(tail)) {
      return "Chromium DirectComposition hit AMD iGPU (dGPU NVENC idle until ffmpeg)";
    }
  } catch {
    // ignore
  }
  return null;
}

export async function inspectHardware({ root = DEFAULT_ROOT, masterRender, processes, gpuOverride = null } = {}) {
  const [cpu, gpu] = await Promise.all([
    measureCpuPct(),
    gpuOverride ? Promise.resolve(gpuOverride) : inspectNvidiaGpu(),
  ]);

  const totalRamBytes = os.totalmem();
  const freeRamBytes = os.freemem();
  const usedRamBytes = totalRamBytes - freeRamBytes;

  let disk = { freeGB: null, totalGB: null, lowSpace: false };
  try {
    const st = fs.statfsSync(root);
    const freeGB = (st.bavail * st.bsize) / 1e9;
    const totalGB = (st.blocks * st.bsize) / 1e9;
    disk = { freeGB, totalGB, lowSpace: freeGB < 5.0 };
  } catch {
    // ignore
  }

  // Distinguish actual execution paths instead of assuming NVIDIA hardware = GPU render
  const jobs = processes?.jobs || [];
  const hasMasterJob = jobs.some((j) => j.kind === "master_render");
  const hasNvencJob = jobs.some((j) => j.usesNvenc || j.kind === "h264_compress" || j.kind === "export_4k");
  const hasAngleJob = jobs.some((j) => j.usesAngleGpu);
  const renderRunning = masterRender?.status === "running" || masterRender?.status === "stitching";

  const nvencActive =
    hasNvencJob || (gpu.available && gpu.encoderUtilPct !== null && gpu.encoderUtilPct > 25 && !renderRunning);
  const cudaActive = gpu.available && gpu.activeProcesses.length > 0;
  const cpuRenderingActive = renderRunning || hasMasterJob;
  const chromiumCompositing = renderRunning
    ? hasAngleJob
      ? "ANGLE (2D SVG still CPU-rasterized)"
      : "Chromium compositing"
    : "idle";

  return {
    cpu: {
      model: cpu.model,
      cores: cpu.cores,
      utilPct: cpu.pct,
    },
    ram: {
      usedGB: usedRamBytes / 1e9,
      totalGB: totalRamBytes / 1e9,
      usedPct: (usedRamBytes / totalRamBytes) * 100,
    },
    disk,
    gpu,
    execution: {
      chromiumCompositing,
      cudaProcessing: cudaActive ? `active (${gpu.activeProcesses.length} proc)` : "inactive (0 CUDA procs)",
      nvencEncoding: nvencActive ? "active (h264_nvenc)" : "idle (master uses CPU libx264)",
      cpuRendering: cpuRenderingActive ? "active (SVG/D3 + libx264)" : "idle",
      diagnostic: checkChromiumGpuDiagnostic(root),
    },
  };
}

// ---------------------------------------------------------------------------
// Full 8-Stage Production Pipeline State
// ---------------------------------------------------------------------------

function fileValid(p, minBytes = 100) {
  return fs.existsSync(p) && fs.statSync(p).size >= minBytes;
}

export function inspectPipeline({ root = DEFAULT_ROOT, episode = "ep001", masterRender, processes } = {}) {
  const outDir = path.join(root, "out");
  const jobs = processes?.jobs || [];
  const hasJob = (kind) => jobs.some((j) => j.kind === kind);

  // 1. Thumbnail generation
  const thumbPng = path.join(outDir, `${episode}-thumbnail.png`);
  const thumbJpg = path.join(outDir, `${episode}-thumbnail.jpg`);
  const thumbDone = fileValid(thumbPng, 1024) && fileValid(thumbJpg, 1024);
  const thumbRunning = hasJob("thumbnail");
  const stageThumb = {
    id: "thumbnail",
    name: "1. Thumbnail generation",
    weight: 5,
    status: thumbDone ? "completed" : thumbRunning ? "running" : "pending",
    progressPct: thumbDone ? 100 : thumbRunning ? 50 : 0,
    detail: thumbDone
      ? `${episode}-thumbnail.jpg (${(fs.statSync(thumbJpg).size / 1024).toFixed(0)} KB)`
      : thumbRunning
      ? "Rendering Thumbnail still"
      : "Not started",
  };

  // 2. Four Shorts renders
  const shortIds = [1, 2, 3, 4];
  const shortMasters = shortIds.map((n) => path.join(outDir, `vshort-${episode}-s${n}-final.mp4`));
  const shortRaw = shortIds.map((n) => path.join(outDir, `vshort-${episode}-s${n}.mp4`));
  const shortsDoneCount = shortMasters.filter((p) => fileValid(p, 10240)).length;
  const shortsRawCount = shortRaw.filter((p) => fileValid(p, 10240)).length;
  const shortsRunning = hasJob("shorts_render");
  const shortsPct = (Math.max(shortsDoneCount, shortsRawCount * 0.8) / 4) * 100;
  const stageShorts = {
    id: "shorts",
    name: "2. Four Shorts renders",
    weight: 15,
    status: shortsDoneCount === 4 ? "completed" : shortsRunning || shortsRawCount > 0 ? "running" : "pending",
    progressPct: shortsDoneCount === 4 ? 100 : Math.min(99, shortsPct),
    detail: `${shortsDoneCount}/4 finalized (1080x1920)`,
  };

  // 3. Episode 001 master render
  const stageMaster = {
    id: "master_render",
    name: `3. ${episode} master render`,
    weight: 50,
    status:
      masterRender.status === "completed"
        ? "completed"
        : masterRender.status === "failed"
        ? "failed"
        : masterRender.status === "running" || masterRender.status === "stitching"
        ? "running"
        : "pending",
    progressPct: masterRender.pct,
    detail:
      masterRender.status === "completed"
        ? `${episode}.mp4 ready (${masterRender.renderedFrames.toLocaleString()}f)`
        : masterRender.status === "failed"
        ? `Process missing before ${episode}.mp4 written`
        : masterRender.status === "stitching"
        ? "Muxing audio & stitching MP4"
        : masterRender.status === "running"
        ? `${masterRender.pct.toFixed(1)}% (Sc ${masterRender.currentScene?.idx || 0}/${masterRender.totalScenes})`
        : "Waiting",
  };

  // 4. Audio normalization (-14 LUFS)
  const finalMp4 = path.join(outDir, `${episode}-final.mp4`);
  const normDone = fileValid(finalMp4, 10240);
  const normRunning = hasJob("audio_norm");
  const stageNorm = {
    id: "audio_norm",
    name: "4. Audio normalization",
    weight: 10,
    status: normDone ? "completed" : normRunning ? "running" : "pending",
    progressPct: normDone ? 100 : normRunning ? 50 : 0,
    detail: normDone
      ? `${episode}-final.mp4 (${(fs.statSync(finalMp4).size / 1e6).toFixed(1)} MB, -14 LUFS)`
      : normRunning
      ? "Running finalize.ps1 (-14 LUFS)"
      : "Queued after master render",
  };

  // 5. H.264 compression (NVENC upload copies)
  const shortUploads = shortIds.map((n) => path.join(outDir, `vshort-${episode}-s${n}-upload.mp4`));
  const uploadsDone = shortUploads.filter((p) => fileValid(p, 10240)).length;
  const compressRunning = hasJob("h264_compress");
  const stageCompress = {
    id: "h264_compress",
    name: "5. H.264 compression",
    weight: 8,
    status: uploadsDone === 4 && !compressRunning ? "completed" : compressRunning ? "running" : uploadsDone > 0 ? "running" : "pending",
    progressPct: uploadsDone === 4 && !compressRunning ? 100 : (uploadsDone / 4) * 100,
    detail: compressRunning ? `NVENC shrinking (${uploadsDone}/4 done)` : `${uploadsDone}/4 upload MP4s (NVENC)`,
  };

  // 6. 4K export if enabled
  const fourKMp4 = path.join(outDir, `${episode}-4k-final.mp4`);
  const fourKDone = fileValid(fourKMp4, 10240);
  const fourKRunning = hasJob("export_4k");
  const fourKEnabledInCmd = jobs.some((j) => /-Export4K|--4k/i.test(j.cmd));
  const stage4k = {
    id: "export_4k",
    name: "6. 4K export (optional)",
    weight: fourKDone || fourKRunning || fourKEnabledInCmd ? 5 : 0,
    status: fourKDone ? "completed" : fourKRunning ? "running" : fourKEnabledInCmd ? "pending" : "skipped",
    progressPct: fourKDone ? 100 : fourKRunning ? 50 : 0,
    detail: fourKDone
      ? `${episode}-4k-final.mp4 (${(fs.statSync(fourKMp4).size / 1e6).toFixed(1)} MB)`
      : fourKRunning
      ? "Encoding 3840x2160 NVENC"
      : fourKEnabledInCmd
      ? "Queued (-Export4K)"
      : "Not enabled",
  };

  // 7. Final video inspection (must occur AFTER ep001-final.mp4 exists)
  const framesDir = path.join(outDir, "frames");
  const inspectRunning = hasJob("inspection");
  let inspectDone = false;
  if (normDone && fs.existsSync(framesDir)) {
    const finalMtime = fs.statSync(finalMp4).mtimeMs;
    const masterFrames = fs
      .readdirSync(framesDir)
      .filter((f) => new RegExp(`^${episode}`, "i").test(f) || fs.statSync(path.join(framesDir, f)).mtimeMs >= finalMtime);
    inspectDone = masterFrames.length > 0;
  }
  const stageInspect = {
    id: "inspection",
    name: "7. Final video inspection",
    weight: 4,
    status: inspectDone ? "completed" : inspectRunning ? "running" : "pending",
    progressPct: inspectDone ? 100 : inspectRunning ? 50 : 0,
    detail: inspectDone ? "Master frames verified" : normDone ? "Pending frame check" : "Awaiting final MP4",
  };

  // 8. Output package completion
  const pkgChecks = [
    path.join(outDir, `${episode}-captions.srt`),
    path.join(outDir, `${episode}-youtube.txt`),
    path.join(outDir, "platforms-copy.md"),
    thumbJpg,
    ...shortUploads,
    finalMp4,
  ];
  const pkgReady = pkgChecks.filter((p) => fileValid(p, 100)).length;
  const stagePackage = {
    id: "package",
    name: "8. Output package",
    weight: 4,
    status: pkgReady === pkgChecks.length ? "completed" : normDone ? "running" : "pending",
    progressPct: (pkgReady / pkgChecks.length) * 100,
    detail: `${pkgReady}/${pkgChecks.length} deliverables ready`,
  };

  const stages = [stageThumb, stageShorts, stageMaster, stageNorm, stageCompress, stage4k, stageInspect, stagePackage];
  const activeWeight = stages.reduce((a, s) => a + (s.status === "skipped" ? 0 : s.weight), 0);
  const earnedWeight = stages.reduce(
    (a, s) => a + (s.status === "skipped" ? 0 : (s.weight * Math.max(0, Math.min(100, s.progressPct))) / 100),
    0
  );
  const pipelinePct = activeWeight > 0 ? (earnedWeight / activeWeight) * 100 : 0;

  const counts = { completed: 0, running: 0, pending: 0, failed: 0, skipped: 0 };
  for (const s of stages) counts[s.status]++;

  return { stages, pipelinePct, counts };
}

// ---------------------------------------------------------------------------
// Complete Snapshot Aggregator
// ---------------------------------------------------------------------------

export async function collectSnapshot(opts = {}) {
  const root = opts.root || DEFAULT_ROOT;
  const episode = opts.episode || "ep001";
  const timeline = loadTimeline(root);
  const processes = await detectPipelineProcesses();
  const masterRender = inspectMasterRender({
    root,
    episode,
    tempBase: opts.tempBase || os.tmpdir(),
    timeline,
    processes,
  });
  const pipeline = inspectPipeline({ root, episode, masterRender, processes });
  const hardware = await inspectHardware({ root, masterRender, processes });

  // Account for remaining pipeline stages in total pipeline ETA
  const remainingPostRenderSec =
    (pipeline.stages[3].status === "completed" ? 0 : 60) + // audio norm
    (pipeline.stages[5].status === "pending" ? 120 : 0) + // 4K if enabled
    (pipeline.stages[6].status === "completed" ? 0 : 15); // inspection

  return {
    timestampMs: Date.now(),
    episode,
    title: timeline.title,
    masterRender,
    pipeline,
    hardware,
    processes,
    remainingPostRenderSec,
  };
}

// ---------------------------------------------------------------------------
// Claude-Style Fixed Dashboard Layout & Zero-Flicker ANSI Diff Renderer
// ---------------------------------------------------------------------------

export function formatSingleLineSnapshot(snap) {
  const mr = snap.masterRender;
  const pl = snap.pipeline;
  const etaStr =
    mr.status === "completed"
      ? "done"
      : mr.eta?.pointSec !== null
      ? `~${fmtShortDur(mr.eta.pointSec)} left`
      : "ETA --";
  return `${snap.episode} [${renderBar(mr.pct, 20, false)}] ${mr.pct.toFixed(1)}% (${mr.renderedFrames.toLocaleString()}/${mr.totalFrames.toLocaleString()}) | Pipeline ${pl.pipelinePct.toFixed(1)}% | ${fmtShortDur(mr.elapsedSec)} elapsed | ${etaStr}`;
}

export function buildDashboardLines(snap, { cols = 80, rows = 30, verbose = false, useColor = false } = {}) {
  const w = Math.max(40, cols - 1);
  const mr = snap.masterRender;
  const pl = snap.pipeline;
  const hw = snap.hardware;
  const c = useColor
    ? {
        bold: "\x1b[1m",
        dim: "\x1b[90m",
        cyan: "\x1b[36m",
        green: "\x1b[32m",
        yellow: "\x1b[33m",
        red: "\x1b[31m",
        reset: "\x1b[0m",
      }
    : { bold: "", dim: "", cyan: "", green: "", yellow: "", red: "", reset: "" };

  const rule = `${c.dim}${"─".repeat(Math.min(w, 88))}${c.reset}`;
  const barW = Math.max(12, Math.min(28, w - 52));

  // ETA formatting (range if unstable)
  let etaText = "--";
  if (mr.status === "completed") etaText = "Done";
  else if (mr.status === "failed") etaText = "Interrupted";
  else if (mr.eta?.pointSec !== null) {
    etaText = mr.eta.unstable
      ? `${fmtShortDur(mr.eta.lowSec)}–${fmtShortDur(mr.eta.highSec)} (~${fmtClock(mr.completionTimeMs)})`
      : `~${fmtDuration(mr.eta.pointSec)} (~${fmtClock(mr.completionTimeMs)})`;
  }

  const srcTag = mr.isEstimated ? `${c.yellow}est${c.reset}` : `${c.green}exact${c.reset}`;
  const statusBadge =
    mr.status === "completed"
      ? `${c.green}DONE${c.reset}`
      : mr.status === "failed"
      ? `${c.red}INTERRUPTED${c.reset}`
      : `${c.cyan}${mr.status.toUpperCase()}${c.reset}`;

  const lines = [
    `${c.bold}Empires of Africa${c.reset} · ${snap.episode} (${mr.compositionId})  [${statusBadge}]  ${c.dim}@ ${fmtClock(snap.timestampMs)}${c.reset}`,
    rule,
    `${c.bold}Master  ${c.reset} [${renderBar(mr.pct, barW, useColor)}] ${mr.pct.toFixed(1).padStart(5)}%  ${mr.renderedFrames.toLocaleString()}/${mr.totalFrames.toLocaleString()} f (${srcTag})`,
    `Scene   ${mr.currentScene ? `${mr.currentScene.idx}/${mr.totalScenes} (${mr.currentScene.type}${mr.currentScene.hasMap ? "+map" : ""})` : "--"}  |  Speed: ${mr.fpsCurrent.toFixed(2)} cur / ${mr.fpsAvg.toFixed(2)} avg / ${mr.fpsRecent.toFixed(2)} rec f/s`,
    `Time    Elapsed ${fmtDuration(mr.elapsedSec)}  |  ETA: ${etaText}`,
    rule,
    `${c.bold}Pipeline${c.reset} [${renderBar(pl.pipelinePct, barW, useColor)}] ${pl.pipelinePct.toFixed(1).padStart(5)}%  (${pl.counts.completed} done, ${pl.counts.running} run, ${pl.counts.pending} pend${pl.counts.failed ? `, ${pl.counts.failed} fail` : ""})`,
  ];

  // Compact vs full stage rows depending on terminal height
  const compactStages = w < 68 || rows < 24;
  if (compactStages) {
    for (let i = 0; i < pl.stages.length; i += 2) {
      const a = pl.stages[i];
      const b = pl.stages[i + 1];
      const fmtS = (s) => {
        const icon =
          s.status === "completed" ? `${c.green}✓${c.reset}` : s.status === "running" ? `${c.cyan}▶${c.reset}` : s.status === "failed" ? `${c.red}✗${c.reset}` : `${c.dim}·${c.reset}`;
        return `${icon} ${s.name.replace(/^\d+\.\s*/, "")}: ${s.progressPct.toFixed(0)}%`;
      };
      lines.push(b ? `${padVisible(fmtS(a), Math.floor(w / 2) - 1)}  ${fmtS(b)}` : fmtS(a));
    }
  } else {
    for (const s of pl.stages) {
      const icon =
        s.status === "completed"
          ? `${c.green}✓${c.reset}`
          : s.status === "running"
          ? `${c.cyan}▶${c.reset}`
          : s.status === "failed"
          ? `${c.red}✗${c.reset}`
          : `${c.dim}·${c.reset}`;
      const label = padVisible(`${icon} ${s.name}`, 28);
      const stateStr = padVisible(s.status, 9);
      lines.push(`${label} ${stateStr} ${s.detail}`);
    }
  }

  lines.push(rule);

  // Hardware & Execution block
  if (hw.gpu.available) {
    const g = hw.gpu;
    const gpuProcs = g.activeProcesses.length > 0 ? `${g.activeProcesses.length} active` : "0 active";
    lines.push(
      `GPU     ${g.name.replace("NVIDIA GeForce ", "")}: ${g.gpuUtilPct ?? "--"}% | VRAM ${g.vramUsedMiB ?? "--"}/${g.vramTotalMiB ?? "--"} MiB | ${g.tempC ?? "--"}°C | NVENC ${g.encoderUtilPct ?? "--"}% | Procs: ${gpuProcs}`
    );
  } else {
    lines.push(`GPU     nvidia-smi unavailable`);
  }

  const diskWarn = hw.disk.lowSpace ? ` ${c.red}(LOW DISK!)${c.reset}` : "";
  lines.push(
    `System  CPU ${hw.cpu.utilPct.toFixed(0)}% (${hw.cpu.cores}T) | RAM ${hw.ram.usedGB.toFixed(1)}/${hw.ram.totalGB.toFixed(1)} GB (${hw.ram.usedPct.toFixed(0)}%) | Disk ${hw.disk.freeGB !== null ? hw.disk.freeGB.toFixed(1) : "--"} GB free${diskWarn}`
  );
  lines.push(
    `Exec    Comp: ${hw.execution.chromiumCompositing} | CUDA: ${hw.gpu.activeProcesses.length > 0 ? "active" : "off"} | NVENC: ${hw.execution.nvencEncoding.startsWith("active") ? "active" : "idle (libx264)"}`
  );

  // Process tree summary
  const procSummary =
    snap.processes.access === "full"
      ? snap.processes.jobs.length > 0
        ? snap.processes.jobs.map((j) => `${j.kind}#${j.rootPid}(${j.processCount}p)`).join(", ")
        : "none detected"
      : `${snap.processes.access} visibility (sandbox)`;
  lines.push(`Procs   ${procSummary}  |  CPU render: ${hw.execution.cpuRendering}`);

  if (verbose) {
    lines.push(rule);
    if (hw.execution.diagnostic) lines.push(`Note    ${hw.execution.diagnostic}`);
    lines.push(`Source  ${mr.source}${mr.tempDir ? ` | ${path.basename(mr.tempDir)}` : ""}`);
    if (snap.processes.jobs.length > 0) {
      for (const j of snap.processes.jobs.slice(0, 4)) {
        lines.push(`  Job   [${j.kind}] pid=${j.rootPid} (${j.processCount} procs): ${j.cmd || j.rootName}`);
      }
    }
  }

  lines.push(`${c.dim}Read-only monitor · 2s poll · Ctrl+C to exit${c.reset}`);
  return lines.map((l) => padVisible(l, w));
}

export class AnsiDashboard {
  constructor(stream = process.stdout) {
    this.stream = stream;
    this.drawnRows = [];
    this.lastCols = 0;
    this.lastRows = 0;
    this.initialized = false;
  }

  render(lines, cols, rows) {
    if (!this.initialized) {
      this.stream.write(lines.join("\n") + "\n");
      this.drawnRows = [...lines];
      this.lastCols = cols;
      this.lastRows = rows;
      this.initialized = true;
      return 1;
    }

    const resized = cols !== this.lastCols || rows !== this.lastRows || lines.length !== this.drawnRows.length;
    if (resized) {
      const oldLen = this.drawnRows.length;
      let buf = oldLen > 0 ? `\x1b[${oldLen}A\r` : "\r";
      const maxLen = Math.max(oldLen, lines.length);
      for (let i = 0; i < maxLen; i++) {
        const text = i < lines.length ? lines[i] : " ".repeat(Math.max(20, cols - 1));
        buf += text + "\n";
      }
      if (oldLen > lines.length) {
        buf += `\x1b[${oldLen - lines.length}A\r`;
      }
      this.stream.write(buf);
      this.drawnRows = [...lines];
      this.lastCols = cols;
      this.lastRows = rows;
      return maxLen;
    }

    // Diff-update ONLY changed rows via relative ANSI cursor moves (zero flicker)
    const total = this.drawnRows.length;
    let curRow = total;
    let buf = "";
    let changed = 0;

    for (let i = 0; i < total; i++) {
      if (lines[i] === this.drawnRows[i]) continue;
      const delta = curRow - i;
      if (delta > 0) buf += `\x1b[${delta}A\r`;
      else if (delta < 0) buf += `\x1b[${-delta}B\r`;
      else buf += "\r";
      buf += lines[i];
      curRow = i;
      this.drawnRows[i] = lines[i];
      changed++;
    }

    if (changed === 0) return 0;
    if (curRow < total) buf += `\x1b[${total - curRow}B\r`;
    this.stream.write(buf);
    return changed;
  }
}

// ---------------------------------------------------------------------------
// Watch & Pipeline Execution Modes
// ---------------------------------------------------------------------------

async function runDashboard(opts) {
  const isTTY = Boolean(process.stdout.isTTY);
  const useColor = isTTY && !process.env.NO_COLOR;

  if (opts.json) {
    const snap = await collectSnapshot({ episode: opts.episode });
    console.log(JSON.stringify(snap, null, 2));
    return;
  }

  if (opts.once) {
    const snap = await collectSnapshot({ episode: opts.episode });
    const lines = buildDashboardLines(snap, {
      cols: process.stdout.columns || 90,
      rows: process.stdout.rows || 32,
      verbose: opts.verbose,
      useColor,
    });
    console.log(lines.map((l) => l.trimEnd()).join("\n"));
    return;
  }

  // Requirement A.11: non-TTY falls back to a clean single-line snapshot
  if (!isTTY) {
    const snap = await collectSnapshot({ episode: opts.episode });
    console.log(formatSingleLineSnapshot(snap));
    return;
  }

  const renderer = new AnsiDashboard(process.stdout);
  let busy = false;
  let stopped = false;

  const hideCursor = () => process.stdout.write("\x1b[?25l");
  const showCursor = () => process.stdout.write("\x1b[?25h");

  const cleanup = () => {
    if (stopped) return;
    stopped = true;
    showCursor();
    process.stdout.write("\n");
    process.exit(0);
  };
  process.on("SIGINT", cleanup);
  process.on("SIGTERM", cleanup);

  const tick = async () => {
    if (busy || stopped) return;
    busy = true;
    try {
      const snap = await collectSnapshot({ episode: opts.episode });
      const cols = process.stdout.columns || 80;
      const rows = process.stdout.rows || 30;
      const lines = buildDashboardLines(snap, { cols, rows, verbose: opts.verbose, useColor });
      renderer.render(lines, cols, rows);
    } finally {
      busy = false;
    }
  };

  process.stdout.on("resize", () => {
    void tick();
  });

  hideCursor();
  await tick();
  setInterval(() => {
    void tick();
  }, opts.intervalMs);
}

function runPipelineMode(opts) {
  const tl = loadTimeline(DEFAULT_ROOT);
  const startMs = Date.now();
  const rawOut = `out/${opts.episode}.mp4`;
  const finalOut = `out/${opts.episode}-final.mp4`;
  const fourKOut = `out/${opts.episode}-4k-final.mp4`;
  const statePath = path.join(DEFAULT_ROOT, "out", `.${opts.episode}-render-state.json`);

  let renderedFrames = 0;
  let totalFrames = tl.totalFrames;
  let stage = "rendering";

  const writeState = () => {
    const elapsedSec = Math.max(1, (Date.now() - startMs) / 1000);
    fs.mkdirSync(path.dirname(statePath), { recursive: true });
    fs.writeFileSync(
      statePath,
      JSON.stringify({
        compositionId: "HistoryVideo",
        renderedFrames,
        totalFrames,
        fpsCurrent: renderedFrames / elapsedSec,
        stage,
        startedAtMs: startMs,
      })
    );
  };

  const npxCmd = process.platform === "win32" ? "npx.cmd" : "npx";
  const remotion = spawn(
    npxCmd,
    [
      "remotion",
      "render",
      "HistoryVideo",
      rawOut,
      "--gl=angle",
      "--hardware-acceleration=if-possible",
      "--image-format=jpeg",
      "--timeout=90000",
    ],
    { cwd: DEFAULT_ROOT, shell: process.platform === "win32" }
  );

  const onChunk = (buf) => {
    const text = buf.toString();
    const m = text.match(/Rendered\s+(\d+)\/(\d+)/);
    if (m) {
      renderedFrames = Number(m[1]);
      totalFrames = Number(m[2]);
      stage = "rendering";
      writeState();
    } else if (/Stitching|Encoding|Muxing/i.test(text)) {
      stage = "stitching";
      writeState();
    }
  };
  remotion.stdout.on("data", onChunk);
  remotion.stderr.on("data", onChunk);

  remotion.on("close", (code) => {
    if (code !== 0) process.exit(code || 1);
    stage = "normalizing";
    writeState();
    const fin = spawn(
      "powershell",
      ["-ExecutionPolicy", "Bypass", "-File", "scripts\\finalize.ps1", rawOut, finalOut],
      { cwd: DEFAULT_ROOT, stdio: "inherit" }
    );
    fin.on("close", (fCode) => {
      if (fCode !== 0) process.exit(fCode || 1);
      if (!opts.export4k) {
        try { fs.unlinkSync(statePath); } catch {}
        process.exit(0);
      }
      const ff = spawn(
        "ffmpeg",
        [
          "-v", "error", "-y", "-i", finalOut,
          "-vf", "scale=3840:2160:flags=lanczos",
          "-c:v", "h264_nvenc", "-preset", "p6", "-rc", "vbr", "-cq", "19",
          "-b:v", "30M", "-maxrate", "40M", "-bufsize", "60M",
          "-c:a", "copy", "-movflags", "+faststart", fourKOut,
        ],
        { cwd: DEFAULT_ROOT, stdio: "inherit" }
      );
      ff.on("close", (kCode) => {
        try { fs.unlinkSync(statePath); } catch {}
        process.exit(kCode || 0);
      });
    });
  });
}

const isMain = process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href;
if (isMain) {
  const opts = parseArgs(process.argv.slice(2));
  if (opts.help) {
    printHelp();
    process.exit(0);
  }
  if (opts.run) runPipelineMode(opts);
  else void runDashboard(opts);
}
