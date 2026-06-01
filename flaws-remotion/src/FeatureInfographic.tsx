import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig, Easing } from "remotion";
import { makeTransform, scale as scaleTransform, translateY, translateX } from "@remotion/animation-utils";
import { loadFont as loadOutfit } from "@remotion/google-fonts/Outfit";
import { loadFont as loadPoppins } from "@remotion/google-fonts/Poppins";
import {
  Search, Zap, Shield, Brain, Video, Mic, FileText, Globe, Lock,
  Cpu, Star, CheckCircle, Sparkles, Clock, Database, Eye, Download,
  Layers, Wand2, ArrowRight, TrendingUp, Users, Rocket, Target,
} from "lucide-react";

const { fontFamily: DISPLAY_FONT } = loadOutfit();
const { fontFamily: BODY_FONT } = loadPoppins();

export type FeatureProps = {
  textOverlay: string;
  caption: string;
  primaryColor: string;
  secondaryColor: string;
  icon: string | null;
  index: number;
};

const ICON_MAP: Record<string, React.FC<{ size: number; color: string; strokeWidth: number }>> = {
  Search, Zap, Shield, Brain, Video, Mic, FileText, Globe, Lock,
  Cpu, Star, CheckCircle, Sparkles, Clock, Database, Eye, Download,
  Layers, Wand2, ArrowRight, TrendingUp, Users, Rocket, Target,
};

function isLight(hex: string): boolean {
  const c = hex.replace("#", "");
  const r = parseInt(c.slice(0, 2), 16), g = parseInt(c.slice(2, 4), 16), b = parseInt(c.slice(4, 6), 16);
  return (r * 299 + g * 587 + b * 114) / 1000 > 155;
}

// ── Shared: Floating particles ────────────────────────────────────────────────
const Particles: React.FC<{ color: string }> = ({ color }) => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{ pointerEvents: "none", overflow: "hidden" }}>
      {Array.from({ length: 10 }, (_, i) => {
        const x = (i * 137.5) % 100;
        const y = ((frame * (0.2 + (i % 3) * 0.1) + i * 30) % 115) - 8;
        const opacity = interpolate(Math.sin(frame * 0.035 + i), [-1, 1], [0.04, 0.16]);
        return <div key={i} style={{ position: "absolute", left: `${x}%`, top: `${y}%`, width: 4 + (i % 4) * 3, height: 4 + (i % 4) * 3, borderRadius: "50%", background: color, opacity }} />;
      })}
    </AbsoluteFill>
  );
};

// ── TEMPLATE 0: "STAT CARD" — headline + bullets + animated counter ───────────
const Template0: React.FC<FeatureProps> = ({ textOverlay, caption, primaryColor, secondaryColor, icon }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = secondaryColor === "#FFFFFF" || secondaryColor === "#ffffff" ? primaryColor + "88" : secondaryColor;
  const cardEnter = spring({ frame, fps, config: { damping: 140, stiffness: 90 }, durationInFrames: 22 });
  const lineW = interpolate(frame, [16, 42], [0, 260], { extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
  const counter = Math.round(interpolate(frame, [20, 58], [0, 94], { extrapolateRight: "clamp", easing: Easing.out(Easing.quad) }));
  const IconComp = icon ? ICON_MAP[icon] : null;
  const bullets = caption.split(/(?<=[.!?])\s+/).map(s => s.trim()).filter(s => s.length > 8).slice(0, 3);

  return (
    <AbsoluteFill style={{ background: "#080810", justifyContent: "center", alignItems: "center" }}>
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 80% 55% at 30% 40%, ${primaryColor}1a 0%, transparent 65%)`, pointerEvents: "none" }} />
      <Particles color={primaryColor} />
      <div style={{ position: "absolute", bottom: 40, right: 40, fontFamily: DISPLAY_FONT, fontSize: 260, fontWeight: 900, color: `${primaryColor}0c`, lineHeight: 1, userSelect: "none" }}>01</div>
      <div style={{
        background: "rgba(255,255,255,0.045)", backdropFilter: "blur(28px)",
        border: "1px solid rgba(255,255,255,0.09)", borderRadius: 36,
        padding: "52px 48px", width: "86%",
        transform: makeTransform([scaleTransform(interpolate(cardEnter, [0, 1], [0.88, 1])), translateY(interpolate(cardEnter, [0, 1], [60, 0]))]),
        opacity: cardEnter, boxShadow: `0 28px 90px ${primaryColor}24`,
      }}>
        <div style={{ width: lineW, height: 4, background: `linear-gradient(90deg, ${primaryColor}, ${sec})`, borderRadius: 8, marginBottom: 32 }} />
        <div style={{ display: "flex", alignItems: "center", gap: 20, marginBottom: 24 }}>
          {IconComp && (
            <div style={{ width: 76, height: 76, borderRadius: 20, background: `${primaryColor}22`, border: `1px solid ${primaryColor}44`, display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0, opacity: interpolate(frame, [18, 30], [0, 1], { extrapolateRight: "clamp" }) }}>
              <IconComp size={44} color={primaryColor} strokeWidth={1.5} />
            </div>
          )}
          <div style={{ fontFamily: DISPLAY_FONT, fontSize: 64, fontWeight: 900, color: "white", textTransform: "uppercase", letterSpacing: "-0.02em", lineHeight: 1.05 }}>{textOverlay}</div>
        </div>
        <div style={{ height: 1, background: "rgba(255,255,255,0.08)", marginBottom: 24, width: `${interpolate(frame, [25, 44], [0, 100], { extrapolateRight: "clamp" })}%` }} />
        <div style={{ display: "flex", flexDirection: "column", gap: 18, marginBottom: 32 }}>
          {bullets.map((b, bi) => {
            const p = interpolate(frame, [28 + bi * 7, 44 + bi * 7], [0, 1], { extrapolateRight: "clamp" });
            return (
              <div key={bi} style={{ display: "flex", alignItems: "flex-start", gap: 18, opacity: p, transform: `translateX(${interpolate(p, [0, 1], [-28, 0])}px)` }}>
                <div style={{ width: 28, height: 28, borderRadius: "50%", background: `${primaryColor}28`, border: `1.5px solid ${primaryColor}`, display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0, marginTop: 8 }}>
                  <div style={{ width: 8, height: 8, borderRadius: "50%", background: primaryColor }} />
                </div>
                <div style={{ fontFamily: BODY_FONT, fontSize: 36, fontWeight: 400, color: "rgba(255,255,255,0.78)", lineHeight: 1.5 }}>{b}</div>
              </div>
            );
          })}
        </div>
        <div style={{ opacity: interpolate(frame, [42, 54], [0, 1], { extrapolateRight: "clamp" }) }}>
          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 10 }}>
            <div style={{ fontFamily: BODY_FONT, fontSize: 24, color: "rgba(255,255,255,0.4)" }}>{icon ?? "Performance"}</div>
            <div style={{ fontFamily: DISPLAY_FONT, fontSize: 30, color: primaryColor, fontWeight: 700 }}>{counter}%</div>
          </div>
          <div style={{ height: 6, background: "rgba(255,255,255,0.08)", borderRadius: 6 }}>
            <div style={{ height: "100%", borderRadius: 6, background: `linear-gradient(90deg, ${primaryColor}, ${sec})`, width: `${counter}%` }} />
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ── TEMPLATE 1: "BEFORE / AFTER" — vertical stack ────────────────────────────
const Template1: React.FC<FeatureProps> = ({ textOverlay, caption, primaryColor, secondaryColor, icon }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = secondaryColor === "#FFFFFF" || secondaryColor === "#ffffff" ? primaryColor + "88" : secondaryColor;
  const titleEnter = spring({ frame, fps, config: { damping: 160 }, durationInFrames: 18 });
  const beforeEnter = spring({ frame: frame - 10, fps, config: { damping: 140 }, durationInFrames: 20 });
  const afterEnter = spring({ frame: frame - 22, fps, config: { damping: 140 }, durationInFrames: 20 });
  const vsOpacity = interpolate(frame, [28, 40], [0, 1], { extrapolateRight: "clamp" });
  const sentences = caption.split(/(?<=[.!?])\s+/).map(s => s.trim()).filter(s => s.length > 5);
  const beforeText = sentences[0] || "Manual, slow, frustrating";
  const afterText = sentences[1] || "Instant, automated, effortless";

  return (
    <AbsoluteFill style={{ background: "#080810", justifyContent: "center", alignItems: "center", flexDirection: "column", gap: 20, padding: "0 40px" }}>
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 70% 50% at 50% 50%, ${primaryColor}18 0%, transparent 65%)`, pointerEvents: "none" }} />
      <Particles color={primaryColor} />
      <div style={{ fontFamily: DISPLAY_FONT, fontSize: 68, fontWeight: 900, color: "white", textTransform: "uppercase", textAlign: "center", transform: makeTransform([translateY(interpolate(titleEnter, [0, 1], [-40, 0]))]), opacity: titleEnter }}>{textOverlay}</div>
      {/* BEFORE */}
      <div style={{ width: "100%", background: "rgba(239,68,68,0.12)", border: "1.5px solid rgba(239,68,68,0.35)", borderRadius: 24, padding: "28px 36px", transform: makeTransform([translateY(interpolate(beforeEnter, [0, 1], [-50, 0]))]), opacity: beforeEnter }}>
        <div style={{ display: "flex", alignItems: "center", gap: 16, marginBottom: 12 }}>
          <div style={{ fontFamily: DISPLAY_FONT, fontSize: 28, fontWeight: 700, color: "#ef4444", textTransform: "uppercase", letterSpacing: "0.08em" }}>❌ Before</div>
        </div>
        <div style={{ fontFamily: BODY_FONT, fontSize: 38, color: "rgba(255,255,255,0.75)", lineHeight: 1.4 }}>{beforeText}</div>
      </div>
      {/* VS */}
      <div style={{ fontFamily: DISPLAY_FONT, fontSize: 52, fontWeight: 900, color: `${primaryColor}66`, opacity: vsOpacity }}>VS</div>
      {/* AFTER */}
      <div style={{ width: "100%", background: `${primaryColor}18`, border: `1.5px solid ${primaryColor}44`, borderRadius: 24, padding: "28px 36px", transform: makeTransform([translateY(interpolate(afterEnter, [0, 1], [50, 0]))]), opacity: afterEnter }}>
        <div style={{ display: "flex", alignItems: "center", gap: 16, marginBottom: 12 }}>
          <div style={{ fontFamily: DISPLAY_FONT, fontSize: 28, fontWeight: 700, color: primaryColor, textTransform: "uppercase", letterSpacing: "0.08em" }}>✅ After</div>
        </div>
        <div style={{ fontFamily: BODY_FONT, fontSize: 38, color: "rgba(255,255,255,0.85)", lineHeight: 1.4 }}>{afterText}</div>
      </div>
    </AbsoluteFill>
  );
};

// ── TEMPLATE 2: "STEP FLOW" — 3 vertical steps with connecting line ───────────
const Template2: React.FC<FeatureProps> = ({ textOverlay, caption, primaryColor, secondaryColor, icon }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = secondaryColor === "#FFFFFF" || secondaryColor === "#ffffff" ? primaryColor + "88" : secondaryColor;
  const titleEnter = spring({ frame, fps, config: { damping: 160 }, durationInFrames: 18 });
  const lineH = interpolate(frame, [20, 55], [0, 160], { extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
  const sentences = caption.split(/(?<=[.!?])\s+/).map(s => s.trim()).filter(s => s.length > 5).slice(0, 3);
  while (sentences.length < 3) sentences.push("...");

  return (
    <AbsoluteFill style={{ background: "#080810", justifyContent: "center", alignItems: "center", flexDirection: "column", gap: 0, padding: "0 44px" }}>
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 60% 70% at 80% 30%, ${primaryColor}18 0%, transparent 65%)`, pointerEvents: "none" }} />
      <Particles color={primaryColor} />
      <div style={{ fontFamily: DISPLAY_FONT, fontSize: 64, fontWeight: 900, color: "white", textTransform: "uppercase", textAlign: "center", marginBottom: 36, transform: makeTransform([translateY(interpolate(titleEnter, [0, 1], [-40, 0]))]), opacity: titleEnter }}>{textOverlay}</div>
      <div style={{ width: "100%", display: "flex", flexDirection: "column", gap: 0 }}>
        {sentences.map((step, si) => {
          const stepEnter = spring({ frame: frame - 12 - si * 10, fps, config: { damping: 150 }, durationInFrames: 18 });
          return (
            <div key={si} style={{ display: "flex", alignItems: "flex-start", gap: 20 }}>
              {/* Number + line */}
              <div style={{ display: "flex", flexDirection: "column", alignItems: "center", flexShrink: 0 }}>
                <div style={{ width: 52, height: 52, borderRadius: "50%", background: `linear-gradient(135deg, ${primaryColor}, ${sec})`, display: "flex", alignItems: "center", justifyContent: "center", transform: makeTransform([scaleTransform(interpolate(stepEnter, [0, 1], [0.3, 1]))]), opacity: stepEnter }}>
                  <div style={{ fontFamily: DISPLAY_FONT, fontSize: 26, fontWeight: 900, color: isLight(primaryColor) ? "#111" : "#fff" }}>{si + 1}</div>
                </div>
                {si < 2 && <div style={{ width: 3, background: `linear-gradient(to bottom, ${primaryColor}, ${primaryColor}22)`, borderRadius: 3, height: lineH, marginTop: 4 }} />}
              </div>
              {/* Text */}
              <div style={{ paddingTop: 12, paddingBottom: si < 2 ? 24 : 0, opacity: stepEnter, transform: `translateX(${interpolate(stepEnter, [0, 1], [-24, 0])}px)` }}>
                <div style={{ fontFamily: BODY_FONT, fontSize: 38, color: "rgba(255,255,255,0.82)", lineHeight: 1.45 }}>{step}</div>
              </div>
            </div>
          );
        })}
      </div>
      {/* Result badge */}
      <div style={{ marginTop: 28, background: `${primaryColor}22`, border: `1.5px solid ${primaryColor}55`, borderRadius: 100, paddingTop: 14, paddingBottom: 14, paddingLeft: 40, paddingRight: 40, opacity: interpolate(frame, [48, 60], [0, 1], { extrapolateRight: "clamp" }) }}>
        <div style={{ fontFamily: DISPLAY_FONT, fontSize: 32, color: primaryColor, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.05em" }}>Result: {textOverlay}</div>
      </div>
    </AbsoluteFill>
  );
};

// ── TEMPLATE 3: "BIG STAT" — one huge number + context ───────────────────────
const Template3: React.FC<FeatureProps> = ({ textOverlay, caption, primaryColor, secondaryColor, icon }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = secondaryColor === "#FFFFFF" || secondaryColor === "#ffffff" ? primaryColor + "88" : secondaryColor;
  const bgEnter = spring({ frame, fps, config: { damping: 200 }, durationInFrames: 12 });
  const numEnter = spring({ frame: frame - 6, fps, config: { damping: 120, stiffness: 70 }, durationInFrames: 25 });
  const textEnter = spring({ frame: frame - 20, fps, config: { damping: 160 }, durationInFrames: 20 });
  const IconComp = icon ? ICON_MAP[icon] : null;
  const statNum = Math.round(interpolate(frame, [10, 50], [0, 10], { extrapolateRight: "clamp", easing: Easing.out(Easing.quad) }));

  return (
    <AbsoluteFill style={{ background: `linear-gradient(160deg, #080810 0%, ${primaryColor}22 50%, #080810 100%)`, justifyContent: "center", alignItems: "center", flexDirection: "column", gap: 24, opacity: bgEnter }}>
      <Particles color={primaryColor} />
      {/* Big number */}
      <div style={{ display: "flex", alignItems: "flex-end", gap: 8, transform: makeTransform([scaleTransform(interpolate(numEnter, [0, 1], [0.4, 1]))]), opacity: numEnter }}>
        <div style={{ fontFamily: DISPLAY_FONT, fontSize: 200, fontWeight: 900, color: primaryColor, lineHeight: 0.9 }}>{statNum}</div>
        <div style={{ fontFamily: DISPLAY_FONT, fontSize: 80, fontWeight: 900, color: sec, marginBottom: 20 }}>x</div>
      </div>
      <div style={{ fontFamily: DISPLAY_FONT, fontSize: 52, fontWeight: 900, color: "rgba(255,255,255,0.6)", textTransform: "uppercase", letterSpacing: "0.06em", transform: makeTransform([translateY(interpolate(textEnter, [0, 1], [30, 0]))]), opacity: textEnter }}>faster with</div>
      <div style={{ fontFamily: DISPLAY_FONT, fontSize: 72, fontWeight: 900, color: "white", textTransform: "uppercase", textAlign: "center", padding: "0 40px", transform: makeTransform([translateY(interpolate(textEnter, [0, 1], [40, 0]))]), opacity: textEnter }}>{textOverlay}</div>
      {/* Caption */}
      <div style={{ background: "rgba(255,255,255,0.05)", backdropFilter: "blur(20px)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 20, padding: "20px 36px", maxWidth: "88%", opacity: interpolate(frame, [35, 50], [0, 1], { extrapolateRight: "clamp" }) }}>
        <div style={{ fontFamily: BODY_FONT, fontSize: 34, color: "rgba(255,255,255,0.75)", textAlign: "center", lineHeight: 1.5 }}>{caption.split(/[.!?]/)[0]}</div>
      </div>
    </AbsoluteFill>
  );
};

// ── TEMPLATE 4: "FEATURE GRID" — icon + headline + 2 feature pills ───────────
const Template4: React.FC<FeatureProps> = ({ textOverlay, caption, primaryColor, secondaryColor, icon }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = secondaryColor === "#FFFFFF" || secondaryColor === "#ffffff" ? primaryColor + "88" : secondaryColor;
  const cardEnter = spring({ frame, fps, config: { damping: 140, stiffness: 90 }, durationInFrames: 22 });
  const lineW = interpolate(frame, [16, 42], [0, 260], { extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
  const IconComp = icon ? ICON_MAP[icon] : null;
  const sentences = caption.split(/(?<=[.!?])\s+/).map(s => s.trim()).filter(s => s.length > 5).slice(0, 4);

  return (
    <AbsoluteFill style={{ background: "#080810", justifyContent: "center", alignItems: "center" }}>
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 70% 60% at 70% 60%, ${primaryColor}18 0%, transparent 65%)`, pointerEvents: "none" }} />
      <Particles color={primaryColor} />
      <div style={{ position: "absolute", top: -40, left: -40, fontFamily: DISPLAY_FONT, fontSize: 320, fontWeight: 900, color: `${primaryColor}08`, lineHeight: 1, userSelect: "none" }}>04</div>
      <div style={{
        background: "rgba(255,255,255,0.045)", backdropFilter: "blur(28px)",
        border: "1px solid rgba(255,255,255,0.09)", borderRadius: 36,
        padding: "48px 44px", width: "86%",
        transform: makeTransform([scaleTransform(interpolate(cardEnter, [0, 1], [0.88, 1])), translateY(interpolate(cardEnter, [0, 1], [60, 0]))]),
        opacity: cardEnter, boxShadow: `0 28px 90px ${primaryColor}24`,
      }}>
        <div style={{ width: lineW, height: 4, background: `linear-gradient(90deg, ${primaryColor}, ${sec})`, borderRadius: 8, marginBottom: 28 }} />
        {/* Icon + title */}
        <div style={{ display: "flex", alignItems: "center", gap: 20, marginBottom: 32 }}>
          {IconComp && (
            <div style={{ width: 80, height: 80, borderRadius: 22, background: `linear-gradient(135deg, ${primaryColor}33, ${sec}22)`, border: `1px solid ${primaryColor}55`, display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>
              <IconComp size={46} color={primaryColor} strokeWidth={1.5} />
            </div>
          )}
          <div style={{ fontFamily: DISPLAY_FONT, fontSize: 60, fontWeight: 900, color: "white", textTransform: "uppercase", letterSpacing: "-0.02em", lineHeight: 1.05 }}>{textOverlay}</div>
        </div>
        {/* Feature pills grid */}
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          {sentences.map((s, si) => {
            const p = interpolate(frame, [26 + si * 8, 42 + si * 8], [0, 1], { extrapolateRight: "clamp" });
            return (
              <div key={si} style={{ display: "flex", alignItems: "center", gap: 16, background: si % 2 === 0 ? `${primaryColor}14` : "rgba(255,255,255,0.04)", border: `1px solid ${si % 2 === 0 ? primaryColor + "33" : "rgba(255,255,255,0.08)"}`, borderRadius: 16, padding: "16px 24px", opacity: p, transform: `translateX(${interpolate(p, [0, 1], [-30, 0])}px)` }}>
                <div style={{ width: 10, height: 10, borderRadius: "50%", background: si % 2 === 0 ? primaryColor : sec, flexShrink: 0 }} />
                <div style={{ fontFamily: BODY_FONT, fontSize: 34, color: "rgba(255,255,255,0.82)", lineHeight: 1.4 }}>{s}</div>
              </div>
            );
          })}
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ── Main export: picks template based on index ────────────────────────────────
export const FeatureInfographic: React.FC<FeatureProps> = (props) => {
  const template = props.index % 5;
  if (template === 0) return <Template0 {...props} />;
  if (template === 1) return <Template1 {...props} />;
  if (template === 2) return <Template2 {...props} />;
  if (template === 3) return <Template3 {...props} />;
  return <Template4 {...props} />;
};
