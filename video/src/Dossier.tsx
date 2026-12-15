import React from "react";
import { AbsoluteFill, Audio, Img, Sequence, staticFile, useCurrentFrame, interpolate } from "remotion";
import summary from "./summary.json";

export const FPS = 30;
// Six sections = the six voiceover beats. Edit `sec` to retime; audio (if present) is one file played from frame 0.
export const SECTIONS = [
  { id: "hook", sec: 18.8 }, { id: "what", sec: 4.5 }, { id: "how", sec: 26 },
  { id: "asof", sec: 7.2 }, { id: "proof", sec: 28.5 }, { id: "close", sec: 16.1 },
];
const C = { bg: "#0e0e0f", ink: "#ececee", mute: "#8d8d95", acc: "#d6b25e", line: "#26262a", ok: "#5fb98a", bad: "#e0705f" };
const sans = "Inter, system-ui, sans-serif", mono = "ui-monospace, 'IBM Plex Mono', monospace";

const Fade: React.FC<{ children: React.ReactNode; d?: number; y?: number }> = ({ children, d = 0, y = 14 }) => {
  const f = useCurrentFrame(); const o = interpolate(f, [d, d + 14], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return <div style={{ opacity: o, transform: `translateY(${(1 - o) * y}px)` }}>{children}</div>;
};
const Caption: React.FC<{ t: string }> = ({ t }) => (
  <div style={{ position: "absolute", left: 120, right: 120, bottom: 56, color: C.mute, fontFamily: sans, fontSize: 30, lineHeight: 1.35 }}>{t}</div>
);
const Frame: React.FC<{ children: React.ReactNode; caption: string }> = ({ children, caption }) => (
  <AbsoluteFill style={{ background: C.bg, color: C.ink, fontFamily: sans, padding: "90px 120px" }}>
    <div style={{ position: "absolute", top: 44, left: 120, fontSize: 26, fontWeight: 600, letterSpacing: ".02em" }}>
      <span style={{ display: "inline-block", width: 14, height: 14, background: C.acc, marginRight: 12 }} />Dossier</div>
    {children}<Caption t={caption} />
  </AbsoluteFill>
);
const Shot: React.FC<{ src: string; d?: number }> = ({ src, d = 0 }) => (
  <Fade d={d}><Img src={staticFile(src)} style={{ width: 1500, border: `1px solid ${C.line}`, borderRadius: 6 }} /></Fade>
);
const Bar: React.FC<{ label: string; v: number; max: number; color: string; d: number; unit?: string }> = ({ label, v, max, color, d, unit = "%" }) => {
  const f = useCurrentFrame(); const w = interpolate(f, [d, d + 30], [0, (v / max) * 760], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (<div style={{ display: "flex", alignItems: "center", gap: 20, margin: "12px 0", fontSize: 30 }}>
    <div style={{ width: 360, color: C.mute }}>{label}</div><div style={{ height: 34, width: w, background: color, borderRadius: 3 }} />
    <div style={{ fontFamily: mono }}>{v}{unit}</div></div>);
};

const S = summary as any;
const V = S.systems?.vector, D = S.systems?.dossier;

export const Dossier: React.FC<{ voice: string }> = ({ voice }) => {
  let t = 0; const at = (sec: number) => { const s = t; t += Math.round(sec * FPS); return s; };
  const [hook, what, how, asof, proof, close] = SECTIONS.map((s) => ({ from: at(s.sec), dur: Math.round(s.sec * FPS) }));
  return (
    <AbsoluteFill style={{ background: C.bg }}>
      {voice ? <Audio src={staticFile(voice)} /> : null}
      <Sequence from={hook.from} durationInFrames={hook.dur}>
        <Frame caption="Hook: analysts need to say what each outlet reported, and what was known on a given day.">
          <div style={{ marginTop: 170 }}><Fade><div style={{ fontSize: 84, fontWeight: 600, lineHeight: 1.1, maxWidth: 1500 }}>Which fact did a later article replace?</div></Fade>
            <Fade d={40}><div style={{ fontSize: 44, color: C.mute, marginTop: 36, maxWidth: 1400 }}>Vector search returns the closest text. It cannot say what was reported <i>before</i> a date.</div></Fade></div>
        </Frame></Sequence>
      <Sequence from={what.from} durationInFrames={what.dur}>
        <Frame caption="What it is: a news desk with three features, each with receipts.">
          <div style={{ marginTop: 130 }}><Fade><div style={{ fontSize: 64, fontWeight: 600 }}>Dossier, a news desk for analysts</div></Fade>
            {["As-of answers: only reporting published on or before your date", "Outlet compare: what A reported vs what B reported", "Query receipts: the path, numbered citations, tokens and latency"].map((x, i) =>
              <Fade key={i} d={20 + i * 28}><div style={{ fontSize: 42, margin: "34px 0", color: i === 0 ? C.acc : C.ink }}>{i + 1}. {x}</div></Fade>)}</div>
        </Frame></Sequence>
      <Sequence from={how.from} durationInFrames={how.dur}>
        <Frame caption="How it works: simple publisher and date edges in HydraDB anchor every query; SelfGraph loads the text.">
          <div style={{ marginTop: 150, fontFamily: mono, fontSize: 38, lineHeight: 1.9 }}>
            <Fade><div><span style={{ color: C.acc }}>Outlet</span> -PUBLISHED{"{published_at}"}-&gt; <span style={{ color: C.acc }}>Article</span> -&gt; passages</div></Fade>
            <Fade d={50}><div style={{ color: C.mute }}>1. name the outlets in the question, one walk per outlet</div></Fade>
            <Fade d={90}><div style={{ color: C.mute }}>2. keep articles dated on or before the as-of date</div></Fade>
            <Fade d={130}><div style={{ color: C.mute }}>3. rank passages inside each outlet, separately</div></Fade>
            <Fade d={170}><div style={{ color: C.mute }}>4. answer with [n] citations you can open</div></Fade>
            <Fade d={220}><div style={{ marginTop: 20, fontFamily: sans, fontSize: 30, color: C.ink }}>HydraDB 0.5.0 + SelfGraph 0.3.0. One answer path serves the UI and the benchmark.</div></Fade></div>
          <Sequence from={420} durationInFrames={how.dur - 420}><AbsoluteFill style={{ background: C.bg, padding: "90px 120px" }}><Shot src="shot_asof.png" /></AbsoluteFill></Sequence>
        </Frame></Sequence>
      <Sequence from={asof.from} durationInFrames={asof.dur}>
        <Frame caption="As-of: before the reporting, it abstains. On the day, it answers, from that day's articles only, with receipts.">
          <div style={{ display: "flex", gap: 24, marginTop: 70 }}>
            <Sequence from={0} durationInFrames={asof.dur / 2}><Shot src="shot_abstain.png" /></Sequence>
            <Sequence from={asof.dur / 2} durationInFrames={asof.dur / 2}><Shot src="shot_asof.png" /></Sequence></div>
        </Frame></Sequence>
      <Sequence from={proof.from} durationInFrames={proof.dur}>
        <Frame caption="Proof: 200 MultiHop-RAG questions, same model, prompt and budget. Control: vector RAG given the same outlet and date filter matches Dossier, so the filter does the work.">
          {V && D ? <div style={{ marginTop: 100 }}>
            <Fade><div style={{ fontSize: 34, color: C.mute, marginBottom: 30 }}>MultiHop-RAG &middot; {D.n} questions &middot; same model, prompt and context budget</div></Fade>
            <Sequence from={396} layout="none"><div style={{ marginBottom: 26 }}><Fade><div style={{ fontSize: 34, color: C.mute, marginBottom: 6 }}>Temporal questions with a later-dated article in the context</div></Fade>
              <Bar label="Vector RAG" v={V.temporal_questions_with_leak_in_context} max={45} color={C.bad} d={6} unit={` of ${V.temporal_n}`} />
              <Bar label="Dossier" v={D.temporal_questions_with_leak_in_context} max={45} color={C.ok} d={30} unit={` of ${D.temporal_n}`} /></div></Sequence>
            <Sequence from={675} layout="none"><div style={{ marginBottom: 26 }}><Fade><div style={{ fontSize: 34, color: C.mute, marginBottom: 6 }}>Evidence recall in the context</div></Fade>
              <Bar label="Vector RAG" v={V.recall_pct} max={100} color="#5b5b66" d={6} /><Bar label="Dossier" v={D.recall_pct} max={100} color={C.acc} d={26} /></div></Sequence>
            <Sequence from={780} layout="none"><div><Fade><div style={{ fontSize: 34, color: C.mute, marginBottom: 6 }}>Official accuracy: a tie (the confidence interval includes zero)</div></Fade>
              <Bar label="Vector RAG" v={V.official} max={100} color="#5b5b66" d={6} /><Bar label="Dossier" v={D.official} max={100} color={C.acc} d={20} />
              <Fade d={40}><div style={{ fontFamily: mono, fontSize: 28, color: C.mute, marginTop: 8 }}>cost: {(V.usd_per_q * 100).toFixed(3)} vs {(D.usd_per_q * 100).toFixed(3)} cents per question (tokens x an assumed price)</div></Fade></div></Sequence></div> : null}
        </Frame></Sequence>
      <Sequence from={close.from} durationInFrames={close.dur}>
        <Frame caption="Close: rerun every number yourself.">
          <div style={{ marginTop: 200 }}><Fade><div style={{ fontFamily: mono, fontSize: 64, color: C.acc }}>$ make eval</div></Fade>
            <Fade d={30}><div style={{ fontSize: 40, marginTop: 40, color: C.mute }}>Same pipeline as the UI. Cached by default, <span style={{ fontFamily: mono }}>make eval FRESH=1</span> to re-ask the model.</div></Fade>
            <Fade d={70}><div style={{ fontSize: 40, marginTop: 28 }}>MultiHop-RAG (ODC-BY) &middot; SelfGraph &middot; HydraDB</div></Fade></div>
        </Frame></Sequence>
    </AbsoluteFill>
  );
};
