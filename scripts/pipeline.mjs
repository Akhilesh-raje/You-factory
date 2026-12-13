#!/usr/bin/env node
/**
 * One command, any episode, resumable. Replaces render-ep001.ps1 + the manual steps.
 *
 *   node scripts/pipeline.mjs <name> [--shorts ep002-s1,ep002-s2] [--4k] [--concurrency 6]
 *                                    [--chunk 3000] [--keep-chunks] [--only render,mux] [--dry]
 *
 * Stages (each is skipped when its output is newer than its inputs, so a crash or a reboot
 * just means: run the same command again):
 *   gen     scripts/make_<name>.py            -> episode/<name>.json
 *   voice   Kokoro                            -> episode/<name>.timeline.json (+ copied to src/timeline.json)
 *   maps    satellite backgrounds             -> public/maps/*
 *   check   cue words / pacing
 *   mix     narration + SFX pre-mixed         -> out/<name>-audio.wav   (avoids the 140-clip Remotion crash)
 *   render  silent video in resumable chunks  -> out/chunks-<name>/chunk-N.mp4 (retries a stuck chunk twice)
 *   mux     concat + audio + 2-pass -14 LUFS  -> out/<name>-final.mp4
 *   srt     captions                          -> out/<name>-captions.srt
 *   shorts  voice + render + -14 LUFS         -> out/vshort-<id>-final.mp4
 *   4k      optional NVENC upscale            -> out/<name>-4k-final.mp4
 * Writes out/<name>-manifest.json for scripts/upload_youtube.py.
 */
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import crypto from "node:crypto";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
process.chdir(ROOT);
const WIN = process.platform === "win32";
const PY = fs.existsSync(WIN ? ".venv-tts/Scripts/python.exe" : ".venv-tts/bin/python")
  ? (WIN ? ".venv-tts\\Scripts\\python.exe" : ".venv-tts/bin/python") : (WIN ? "python" : "python3");
const NPX = WIN ? "npx.cmd" : "npx";
const NPM = WIN ? "npm.cmd" : "npm";
const FPS = 24;

// ---------- args ----------
const argv = process.argv.slice(2);
const name = argv[0] && !argv[0].startsWith("--") ? argv[0] : null;
const opt = (k, d) => { const i = argv.indexOf(`--${k}`); return i >= 0 && argv[i + 1] && !argv[i + 1].startsWith("--") ? argv[i + 1] : d; };
const flag = (k) => argv.includes(`--${k}`);
if (!name) { console.log(fs.readFileSync(fileURLToPath(import.meta.url), "utf8").split("*/")[0]); process.exit(1); }
const SHORTS = (opt("shorts", "") || "").split(",").filter(Boolean);
const CONC = Number(opt("concurrency", Math.max(2, Math.floor(os.cpus().length / 2))));
const CHUNK = Number(opt("chunk", 3000));
const ONLY = (opt("only", "") || "").split(",").filter(Boolean);
const DRY = flag("dry");
const want = (s) => !ONLY.length || ONLY.includes(s);

// ---------- helpers ----------
const t0 = Date.now();
const times = {};
const mtime = (f) => (fs.existsSync(f) ? fs.statSync(f).mtimeMs : 0);
const fresh = (out, ...ins) => mtime(out) > 0 && ins.every((i) => mtime(i) <= mtime(out));
const log = (m) => console.log(`[${((Date.now() - t0) / 60000).toFixed(1).padStart(5)} min] ${m}`);
function run(cmd, args, { env = {}, capture = false, allowFail = false } = {}) {
  log(`$ ${cmd} ${args.join(" ")}`.slice(0, 220));
  if (DRY) return { status: 0, stdout: "", stderr: "" };
  const r = spawnSync(cmd, args, { stdio: capture ? "pipe" : "inherit", encoding: "utf8", env: { ...process.env, ...env }, shell: WIN && /\.cmd$/.test(cmd), maxBuffer: 1 << 28 });
  if (r.status !== 0 && !allowFail) throw new Error(`${cmd} failed (exit ${r.status})`);
  return r;
}
async function stage(id, fn) {
  if (!want(id)) return;
  const s = Date.now();
  log(`── ${id}`);
  await fn();
  times[id] = Math.round((Date.now() - s) / 1000);
}
const readJSON = (f) => JSON.parse(fs.readFileSync(f, "utf8"));
const framesOf = (tl) => tl.scenes.reduce((a, s) => a + Math.round(s.duration * FPS), 0);
const ffDur = (f) => Number(run("ffprobe", ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f], { capture: true }).stdout.trim() || 0);

/** two-pass EBU R128 loudness to -14 LUFS (YouTube's reference) */
function loudnorm(input, output, extraIn = [], maps = []) {
  const m = run("ffmpeg", ["-hide_banner", "-i", extraIn.length ? extraIn[1] : input, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-vn", "-f", "null", "-"], { capture: true });
  const j = DRY ? { input_i: -20, input_tp: -3, input_lra: 5, input_thresh: -30, target_offset: 0 } : JSON.parse((m.stderr.match(/\{[\s\S]*?"input_i"[\s\S]*?\}/) || ["{}"])[0]);
  const f = `loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=${j.input_i}:measured_TP=${j.input_tp}:measured_LRA=${j.input_lra}:measured_thresh=${j.input_thresh}:offset=${j.target_offset}:linear=true`;
  run("ffmpeg", ["-v", "error", "-y", "-i", input, ...extraIn, ...maps, "-c:v", "copy", "-af", f, "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", "-movflags", "+faststart", output]);
}

// ---------- paths ----------
const EP = `episode/${name}.json`;
const TL = `episode/${name}.timeline.json`;
const GEN = `scripts/make_${name}.py`;
const AUDIO = `out/${name}-audio.wav`;
const CH = `out/chunks-${name}`;
const SILENT = `out/${name}-video.mp4`;
const FINAL = `out/${name}-final.mp4`;
fs.mkdirSync("out", { recursive: true });

try {
  await stage("gen", () => { if (fs.existsSync(GEN) && !fresh(EP, GEN)) run(PY, [GEN]); });
  if (!fs.existsSync(EP) && !DRY) throw new Error(`${EP} not found. Write scripts/make_${name}.py first.`);

  await stage("voice", () => {
    if (!fresh(TL, EP)) { run(NPM, ["run", "-s", "voice:local", "--", EP]); if (!DRY) fs.copyFileSync("src/timeline.json", TL); }
    else log("voice is up to date (narration unchanged), re-using it");
  });
  // the render always reads src/timeline.json: make sure it is THIS episode's
  if (fs.existsSync(TL) && !DRY) fs.copyFileSync(TL, "src/timeline.json");

  await stage("maps", () => { if (!fresh("public/maps/views.json", TL)) run(NPM, ["run", "-s", "maps"]); });
  await stage("check", () => run(NPM, ["run", "-s", "check"], { env: { TOPIC: name } }));

  await stage("mix", () => { if (!fresh(AUDIO, TL)) run(PY, ["scripts/mix_audio.py"], { env: { MIX_OUT: AUDIO } }); });

  await stage("render", () => {
    const tl = DRY ? { scenes: [{ duration: 10 }] } : readJSON(TL);
    const total = framesOf(tl);
    const stamp = crypto.createHash("md5").update(DRY ? name : fs.readFileSync(TL)).digest("hex");
    // a changed timeline invalidates old chunks
    if (fs.existsSync(`${CH}/stamp`) && fs.readFileSync(`${CH}/stamp`, "utf8") !== stamp) fs.rmSync(CH, { recursive: true, force: true });
    fs.mkdirSync(CH, { recursive: true });
    fs.writeFileSync(`${CH}/stamp`, stamp);
    const list = [];
    for (let s = 0, i = 1; s < total; s += CHUNK, i++) {
      const e = Math.min(s + CHUNK, total) - 1, f = `${CH}/chunk-${String(i).padStart(3, "0")}.mp4`;
      list.push(f);
      if (fs.existsSync(f)) { log(`chunk ${i} (${s}-${e}) done`); continue; }
      const tmp = f.replace(".mp4", ".part.mp4");
      const args = ["remotion", "render", "HistoryVideo", tmp, `--frames=${s}-${e}`, "--muted", `--concurrency=${CONC}`,
        "--image-format=jpeg", "--jpeg-quality=90", "--timeout=120000", "--log=error", ...(WIN ? ["--gl=angle"] : [])];
      let ok = false;
      for (let attempt = 1; attempt <= 3 && !ok; attempt++) {
        log(`chunk ${i}/${Math.ceil(total / CHUNK)} frames ${s}-${e} (try ${attempt})`);
        ok = run(NPX, args, { allowFail: true }).status === 0;
      }
      if (!ok) throw new Error(`chunk ${i} failed 3 times. Open Remotion Studio at frame ${s} to see the broken shot.`);
      if (!DRY) fs.renameSync(tmp, f);
    }
    fs.writeFileSync(`${CH}/concat.txt`, list.map((f) => `file '${path.resolve(f).replace(/\\/g, "/").replace(/'/g, "'\\''")}'`).join("\n"));
    run("ffmpeg", ["-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", `${CH}/concat.txt`, "-c", "copy", SILENT]);
  });

  await stage("mux", () => { if (!fresh(FINAL, SILENT, AUDIO)) loudnorm(SILENT, FINAL, ["-i", AUDIO], ["-map", "0:v", "-map", "1:a"]); });

  await stage("srt", () => { run(NPM, ["run", "-s", "srt"]); if (!DRY && fs.existsSync("out/captions.srt")) fs.copyFileSync("out/captions.srt", `out/${name}-captions.srt`); });

  await stage("shorts", () => {
    for (const id of SHORTS) {
      const src = `episode/vshorts/${id}.json`, vtl = `episode/vshorts/${id}.timeline.json`;
      if (!fresh(vtl, src)) run(NPM, ["run", "-s", "voice:local", "--", src], { env: { TL_OUT: vtl } });
    }
    if (!DRY) { // rebuild src/vshorts.json from every voiced Short (same as vshorts.sh)
      const out = {};
      // only this run's Shorts: episode/vshorts/ keeps every past episode's files, and bundling all of
      // them made src/vshorts.json (and every Remotion bundle) grow forever
      for (const f of fs.readdirSync("episode/vshorts").filter((f) => f.endsWith(".timeline.json") && (!SHORTS.length || SHORTS.includes(f.replace(".timeline.json", ""))))) {
        const id = f.replace(".timeline.json", ""), j = `episode/vshorts/${id}.json`;
        if (fs.existsSync(j)) out[id] = { title: readJSON(j).shortTitle, scenes: readJSON(`episode/vshorts/${f}`).scenes };
      }
      fs.writeFileSync("src/vshorts.json", JSON.stringify(out));
    }
    for (const id of SHORTS) {
      const raw = `out/vshort-${id}.mp4`, fin = `out/vshort-${id}-final.mp4`;
      if (fresh(fin, `episode/vshorts/${id}.timeline.json`)) { log(`${id} up to date`); continue; }
      const pf = `out/.props-${id}.json`; if (!DRY) fs.writeFileSync(pf, JSON.stringify({ id }));
      run(NPX, ["remotion", "render", "VShort", raw, `--props=${pf}`, `--concurrency=${CONC}`, "--image-format=jpeg", "--log=error", ...(WIN ? ["--gl=angle"] : [])]);
      // Polo's soundtrack under the Short, ducked under her voice (sidechain); skipped on any error
      let src = raw;
      try {
        const secs = ffDur(raw), mus = `out/.music-${id}.wav`, withMusic = `out/vshort-${id}-music.mp4`;
        run(PY, ["scripts/music.py", mus, String(secs), id]);
        run("ffmpeg", ["-v", "error", "-y", "-i", raw, "-i", mus, "-filter_complex",
          "[0:a]asplit=2[v][sc];[1:a]volume=0.30[m];[m][sc]sidechaincompress=threshold=0.02:ratio=6:attack=30:release=350[md];[v][md]amix=inputs=2:duration=first:normalize=0[a]",
          "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", withMusic]);
        src = withMusic;
      } catch (e) { log(`  ${id}: music skipped (${String(e).slice(0, 120)})`); }
      loudnorm(src, fin);
    }
  });

  await stage("4k", () => {
    if (!flag("4k")) return;
    const enc = run("ffmpeg", ["-hide_banner", "-encoders"], { capture: true }).stdout.includes("h264_nvenc") ? ["-c:v", "h264_nvenc", "-preset", "p6", "-cq", "19", "-b:v", "30M"] : ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18"];
    run("ffmpeg", ["-v", "error", "-y", "-i", FINAL, "-vf", "scale=3840:2160:flags=lanczos", ...enc, "-c:a", "copy", "-movflags", "+faststart", `out/${name}-4k-final.mp4`]);
  });

  if (!DRY && !flag("keep-chunks") && fs.existsSync(FINAL)) { fs.rmSync(CH, { recursive: true, force: true }); fs.rmSync(SILENT, { force: true }); }

  // manifest for the uploader
  if (!DRY && fs.existsSync(FINAL)) {
    const tl = readJSON(TL);
    let t = 0; const chapters = [];
    for (const s of tl.scenes) { if (s.type === "title" && s.text) chapters.push({ at: Math.round(t), title: s.text }); t += s.duration; }
    fs.writeFileSync(`out/${name}-manifest.json`, JSON.stringify({
      name, video: FINAL, duration: Math.round(ffDur(FINAL)), captions: `out/${name}-captions.srt`,
      thumbnail: fs.existsSync(`out/${name}-thumbnail.jpg`) ? `out/${name}-thumbnail.jpg` : null,
      metadata: fs.existsSync(`out/${name}-youtube.txt`) ? `out/${name}-youtube.txt` : null, chapters,
      shorts: SHORTS.filter((id) => fs.existsSync(`out/vshort-${id}-final.mp4`)).map((id) => ({ id, video: `out/vshort-${id}-final.mp4`, title: readJSON(`episode/vshorts/${id}.json`).title })),
      stageSeconds: times,
    }, null, 1));
  }
  log(`DONE ${name}  stage times (s): ${JSON.stringify(times)}`);
} catch (e) {
  log(`STOPPED: ${e.message}\nRun the same command again to resume from where it stopped.`);
  process.exit(1);
}
