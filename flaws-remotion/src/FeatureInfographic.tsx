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

// ── TEMPLATE 0: “POWER CARD” — animated mesh bg, headline glow, 3-segment bar ─────
const Template0: React.FC<FeatureProps> = ({ textOverlay, caption, primaryColor, secondaryColor, icon }) => {
  const frame = useCurrentFrame();
  const { fps, width } = useVideoConfig();
  const sec = secondaryColor === "#FFFFFF" || secondaryColor === "#ffffff" ? primaryColor + "99" : secondaryColor;

  // Mesh bg angle slowly rotates
  const meshAngle = interpolate(frame, [0, 300], [120, 200], { extrapolateRight: "clamp" });

  // Card entrance with elastic overshoot
  const cardEnter = spring({ frame, fps, config: { damping: 120, stiffness: 100, mass: 0.8 }, durationInFrames: 24 });

  // Headline word-by-word reveal
  const words = textOverlay.split(" ");

  // Accent line draws in
  const lineW = interpolate(frame, [14, 38], [0, width * 0.76], { extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });

  // 3 animated stat segments
  const seg1 = Math.round(interpolate(frame, [22, 48], [0, 82], { extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) }));
  const seg2 = Math.round(interpolate(frame, [30, 54], [0, 91], { extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) }));
  const seg3 = Math.round(interpolate(frame, [38, 60], [0, 74], { extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) }));

  const IconComp = icon ? ICON_MAP[icon] : null;
  const bullets = caption.split(/(?<=[.!?])\s+/).map(s => s.trim()).filter(s => s.length > 6).slice(0, 3);

  return (
    <AbsoluteFill style={{ background: `linear-gradient(${meshAngle}deg, #060612 0%, ${primaryColor}1a 40%, #060612 70%, ${sec}12 100%)` }}>
      {/* Animated glow orbs */}
      <div style={{ position: "absolute", width: 400, height: 400, borderRadius: "50%", background: `radial-gradient(circle, ${primaryColor}22, transparent 70%)`, top: -80, left: -80, transform: `scale(${interpolate(Math.sin(frame * 0.02), [-1,1], [0.9, 1.15])})` }} />
      <div style={{ position: "absolute", width: 300, height: 300, borderRadius: "50%", background: `radial-gradient(circle, ${sec}18, transparent 70%)`, bottom: 60, right: -40, transform: `scale(${interpolate(Math.sin(frame * 0.025 + 1), [-1,1], [0.85, 1.1])})` }} />
      <Particles color={primaryColor} />

      {/* Main card */}
      <AbsoluteFill style={{ justifyContent: "center", alignItems: "center",
        transform: makeTransform([scaleTransform(interpolate(cardEnter, [0,1], [0.82, 1])), translateY(interpolate(cardEnter, [0,1], [80, 0]))]),
        opacity: interpolate(cardEnter, [0,1], [0, 1]),
      }}>
        <div style={{
          width: "88%",
          background: "rgba(8,8,20,0.75)",
          backdropFilter: "blur(32px) saturate(180%)",
          border: `1px solid ${primaryColor}33`,
          borderRadius: 40,
          padding: "50px 46px",
          boxShadow: `0 0 0 1px ${primaryColor}11, 0 32px 100px ${primaryColor}30, inset 0 1px 0 rgba(255,255,255,0.06)`,
        }}>
          {/* Accent bar */}
          <div style={{ marginBottom: 34 }}>
            <div style={{ height: 5, borderRadius: 5, background: `linear-gradient(90deg, ${primaryColor}, ${sec}, ${primaryColor}55)`, width: lineW }} />
          </div>

          {/* Icon + headline */}
          <div style={{ display: "flex", alignItems: "flex-start", gap: 22, marginBottom: 28 }}>
            {IconComp && (
              <div style={{
                width: 80, height: 80, borderRadius: 22, flexShrink: 0, marginTop: 4,
                background: `linear-gradient(135deg, ${primaryColor}44 0%, ${sec}22 100%)`,
                border: `1.5px solid ${primaryColor}66`,
                boxShadow: `0 8px 32px ${primaryColor}33`,
                display: "flex", alignItems: "center", justifyContent: "center",
                opacity: interpolate(frame, [16, 28], [0, 1], { extrapolateRight: "clamp" }),
                transform: `scale(${interpolate(frame, [16, 28], [0.4, 1], { extrapolateRight: "clamp" })})`,
              }}>
                <IconComp size={44} color={primaryColor} strokeWidth={1.5} />
              </div>
            )}
            <div>
              {words.map((w, wi) => (
                <span key={wi} style={{
                  fontFamily: DISPLAY_FONT, fontSize: 66, fontWeight: 900,
                  color: wi === words.length - 1 ? primaryColor : "white",
                  textTransform: "uppercase", letterSpacing: "-0.025em",
                  textShadow: wi === words.length - 1 ? `0 0 40px ${primaryColor}88` : "none",
                  display: "inline-block", marginRight: 14,
                  opacity: interpolate(frame, [10 + wi * 5, 22 + wi * 5], [0, 1], { extrapolateRight: "clamp" }),
                  transform: `translateY(${interpolate(frame, [10 + wi * 5, 22 + wi * 5], [24, 0], { extrapolateRight: "clamp" })}px)`,
                }}>{w}</span>
              ))}
            </div>
          </div>

          {/* Bullets */}
          <div style={{ display: "flex", flexDirection: "column", gap: 16, marginBottom: 36 }}>
            {bullets.map((b, bi) => {
              const bP = interpolate(frame, [26 + bi * 8, 42 + bi * 8], [0, 1], { extrapolateRight: "clamp" });
              return (
                <div key={bi} style={{ display: "flex", alignItems: "flex-start", gap: 16, opacity: bP, transform: `translateX(${interpolate(bP, [0,1], [-32, 0])}px)` }}>
                  <div style={{ width: 32, height: 32, borderRadius: 10, background: `${primaryColor}22`, border: `1px solid ${primaryColor}55`, display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0, marginTop: 6 }}>
                    <div style={{ width: 10, height: 10, borderRadius: 3, background: primaryColor }} />
                  </div>
                  <div style={{ fontFamily: BODY_FONT, fontSize: 36, fontWeight: 400, color: "rgba(255,255,255,0.80)", lineHeight: 1.5 }}>{b}</div>
                </div>
              );
            })}
          </div>

          {/* 3-segment stat bars */}
          <div style={{ display: "flex", flexDirection: "column", gap: 14, opacity: interpolate(frame, [44, 56], [0, 1], { extrapolateRight: "clamp" }) }}>
            {[["Speed", seg1, primaryColor], ["Accuracy", seg2, sec], ["Efficiency", seg3, primaryColor + "cc"]].map(([label, val, col], i) => (
              <div key={i}>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
                  <div style={{ fontFamily: BODY_FONT, fontSize: 22, color: "rgba(255,255,255,0.45)", fontWeight: 500 }}>{label as string}</div>
                  <div style={{ fontFamily: DISPLAY_FONT, fontSize: 24, color: col as string, fontWeight: 700 }}>{val as number}%</div>
                </div>
                <div style={{ height: 5, background: "rgba(255,255,255,0.07)", borderRadius: 5 }}>
                  <div style={{ height: "100%", borderRadius: 5, background: `linear-gradient(90deg, ${col}, ${col}88)`, width: `${val}%` }} />
                </div>
              </div>
            ))}
          </div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

// ── TEMPLATE 1: "VERSUS" — diagonal bg, impact entrance, branded cards ─────────
const Template1: React.FC<FeatureProps> = ({ textOverlay, caption, primaryColor, secondaryColor, icon }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = secondaryColor === "#FFFFFF" || secondaryColor === "#ffffff" ? primaryColor + "99" : secondaryColor;
  const lineOffset = interpolate(frame, [0, 300], [0, 80], { extrapolateRight: "clamp" });
  const beforeEnter = spring({ frame: frame - 5, fps, config: { damping: 100, stiffness: 120, mass: 0.7 }, durationInFrames: 22 });
  const afterEnter = spring({ frame: frame - 16, fps, config: { damping: 100, stiffness: 120, mass: 0.7 }, durationInFrames: 22 });
  const vsEnter = spring({ frame: frame - 24, fps, config: { damping: 200, stiffness: 300 }, durationInFrames: 12 });
  const titleEnter = spring({ frame, fps, config: { damping: 160 }, durationInFrames: 18 });
  const sentences = caption.split(/(?<=[.!?])\s+/).map(s => s.trim()).filter(s => s.length > 5);
  const beforeText = sentences[0] || "Slow and manual";
  const afterText = sentences.slice(1).join(" ") || "Fast and automated";

  return (
    <AbsoluteFill style={{ background: "#05050f" }}>
      <AbsoluteFill style={{
        backgroundImage: `repeating-linear-gradient(45deg, ${primaryColor}06 0px, ${primaryColor}06 1px, transparent 1px, transparent 28px)`,
        backgroundPosition: `${lineOffset}px ${lineOffset}px`,
        pointerEvents: "none",
      }} />
      <div style={{ position: "absolute", width: 500, height: 500, borderRadius: "50%", background: `radial-gradient(circle, ${primaryColor}18, transparent 65%)`, top: -120, right: -80 }} />
      <div style={{ position: "absolute", width: 400, height: 400, borderRadius: "50%", background: `radial-gradient(circle, ${sec}14, transparent 65%)`, bottom: -80, left: -60 }} />
      <Particles color={primaryColor} />
      <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", flexDirection: "column", gap: 20, padding: "0 40px" }}>
        <div style={{ fontFamily: DISPLAY_FONT, fontSize: 62, fontWeight: 900, color: "white", textTransform: "uppercase", textAlign: "center", letterSpacing: "-0.02em", transform: makeTransform([translateY(interpolate(titleEnter, [0, 1], [-50, 0]))]), opacity: titleEnter }}>{textOverlay}</div>
        <div style={{ width: "100%", background: "rgba(220,38,38,0.08)", backdropFilter: "blur(20px)", border: "1.5px solid rgba(220,38,38,0.3)", borderRadius: 28, padding: "28px 32px", transform: makeTransform([translateY(interpolate(beforeEnter, [0, 1], [-120, 0]))]), opacity: interpolate(beforeEnter, [0, 0.3], [0, 1]), boxShadow: "0 16px 50px rgba(220,38,38,0.15)" }}>
          <div style={{ fontFamily: DISPLAY_FONT, fontSize: 22, fontWeight: 700, color: "#f87171", textTransform: "uppercase", letterSpacing: "0.1em", marginBottom: 10 }}>❌ BEFORE</div>
          <div style={{ fontFamily: BODY_FONT, fontSize: 38, color: "rgba(255,200,200,0.85)", lineHeight: 1.4 }}>{beforeText}</div>
        </div>
        <div style={{ fontFamily: DISPLAY_FONT, fontSize: 48, fontWeight: 900, color: primaryColor, textShadow: `0 0 30px ${primaryColor}`, letterSpacing: "0.15em", transform: `scale(${interpolate(vsEnter, [0, 1], [0.3, 1])}) rotate(${interpolate(vsEnter, [0, 1], [-15, 0])}deg)`, opacity: vsEnter }}>— VS —</div>
        <div style={{ width: "100%", background: `${primaryColor}0e`, backdropFilter: "blur(20px)", border: `1.5px solid ${primaryColor}44`, borderRadius: 28, padding: "28px 32px", transform: makeTransform([translateY(interpolate(afterEnter, [0, 1], [120, 0]))]), opacity: interpolate(afterEnter, [0, 0.3], [0, 1]), boxShadow: `0 16px 50px ${primaryColor}20` }}>
          <div style={{ fontFamily: DISPLAY_FONT, fontSize: 22, fontWeight: 700, color: primaryColor, textTransform: "uppercase", letterSpacing: "0.1em", marginBottom: 10 }}>✅ AFTER</div>
          <div style={{ fontFamily: BODY_FONT, fontSize: 38, color: "rgba(255,255,255,0.88)", lineHeight: 1.4 }}>{afterText}</div>
        </div>
        <div style={{ background: `linear-gradient(90deg, ${primaryColor}22, ${sec}22)`, border: `1px solid ${primaryColor}44`, borderRadius: 100, paddingTop: 12, paddingBottom: 12, paddingLeft: 32, paddingRight: 32, opacity: interpolate(frame, [44, 56], [0, 1], { extrapolateRight: "clamp" }) }}>
          <div style={{ fontFamily: DISPLAY_FONT, fontSize: 28, color: primaryColor, fontWeight: 700, letterSpacing: "0.05em" }}>100x better workflow</div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

// ── TEMPLATE 2: "TIMELINE" — glowing numbered steps, drawing line, branded ─────
const Template2: React.FC<FeatureProps> = ({ textOverlay, caption, primaryColor, secondaryColor, icon }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = secondaryColor === "#FFFFFF" || secondaryColor === "#ffffff" ? primaryColor + "99" : secondaryColor;
  const titleEnter = spring({ frame, fps, config: { damping: 160 }, durationInFrames: 18 });
  const lineH = interpolate(frame, [18, 58], [0, 260], { extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
  const sentences = caption.split(/(?<=[.!?])\s+/).map(s => s.trim()).filter(s => s.length > 5).slice(0, 3);
  while (sentences.length < 3) sentences.push("...");
  const IconComp = icon ? ICON_MAP[icon] : null;

  return (
    <AbsoluteFill style={{ background: "#050510" }}>
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 55% 80% at 20% 50%, ${primaryColor}16 0%, transparent 60%)`, pointerEvents: "none" }} />
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 40% 50% at 85% 80%, ${sec}10 0%, transparent 60%)`, pointerEvents: "none" }} />
      <Particles color={primaryColor} />
      <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", flexDirection: "column", gap: 0, padding: "0 44px" }}>
        {/* Title with icon */}
        <div style={{ display: "flex", alignItems: "center", gap: 18, marginBottom: 40, transform: makeTransform([translateY(interpolate(titleEnter, [0, 1], [-40, 0]))]), opacity: titleEnter }}>
          {IconComp && (
            <div style={{ width: 68, height: 68, borderRadius: 18, background: `linear-gradient(135deg, ${primaryColor}44, ${sec}22)`, border: `1.5px solid ${primaryColor}66`, display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0, boxShadow: `0 8px 32px ${primaryColor}33` }}>
              <IconComp size={38} color={primaryColor} strokeWidth={1.5} />
            </div>
          )}
          <div style={{ fontFamily: DISPLAY_FONT, fontSize: 58, fontWeight: 900, color: "white", textTransform: "uppercase", letterSpacing: "-0.02em", lineHeight: 1.05 }}>{textOverlay}</div>
        </div>

        {/* Steps */}
        <div style={{ width: "100%", display: "flex", flexDirection: "column", gap: 0, position: "relative" }}>
          {/* Drawing line */}
          <div style={{ position: "absolute", left: 33, top: 42, width: 3, height: lineH, background: `linear-gradient(to bottom, ${primaryColor}, ${sec}44)`, borderRadius: 3, zIndex: 0 }} />

          {sentences.map((step, si) => {
            const stepEnter = spring({ frame: frame - 10 - si * 12, fps, config: { damping: 130, stiffness: 100 }, durationInFrames: 20 });
            const glowPulse = interpolate(Math.sin(frame * 0.08 + si * 2), [-1, 1], [0.6, 1.0]);
            return (
              <div key={si} style={{ display: "flex", alignItems: "flex-start", gap: 22, marginBottom: si < 2 ? 24 : 0, zIndex: 1 }}>
                {/* Glowing number circle */}
                <div style={{
                  width: 68, height: 68, borderRadius: "50%", flexShrink: 0,
                  background: `linear-gradient(135deg, ${primaryColor}, ${sec})`,
                  display: "flex", alignItems: "center", justifyContent: "center",
                  boxShadow: `0 0 ${20 * glowPulse}px ${primaryColor}88, 0 0 ${40 * glowPulse}px ${primaryColor}33`,
                  transform: `scale(${interpolate(stepEnter, [0, 1], [0.3, 1])})`,
                  opacity: stepEnter,
                }}>
                  <div style={{ fontFamily: DISPLAY_FONT, fontSize: 30, fontWeight: 900, color: isLight(primaryColor) ? "#111" : "#fff" }}>{si + 1}</div>
                </div>
                {/* Step card */}
                <div style={{
                  flex: 1, background: si % 2 === 0 ? `${primaryColor}0c` : "rgba(255,255,255,0.03)",
                  backdropFilter: "blur(16px)",
                  border: `1px solid ${si % 2 === 0 ? primaryColor + "33" : "rgba(255,255,255,0.07)"}`,
                  borderRadius: 22, padding: "20px 26px",
                  opacity: stepEnter,
                  transform: `translateX(${interpolate(stepEnter, [0, 1], [40, 0])}px)`,
                  boxShadow: si % 2 === 0 ? `0 8px 30px ${primaryColor}18` : "none",
                }}>
                  <div style={{ fontFamily: BODY_FONT, fontSize: 36, color: "rgba(255,255,255,0.85)", lineHeight: 1.45 }}>{step}</div>
                </div>
              </div>
            );
          })}
        </div>

        {/* Result pill */}
        <div style={{ marginTop: 32, background: `linear-gradient(90deg, ${primaryColor}28, ${sec}18)`, border: `1.5px solid ${primaryColor}55`, borderRadius: 100, paddingTop: 14, paddingBottom: 14, paddingLeft: 40, paddingRight: 40, opacity: interpolate(frame, [52, 64], [0, 1], { extrapolateRight: "clamp" }), boxShadow: `0 8px 40px ${primaryColor}22` }}>
          <div style={{ fontFamily: DISPLAY_FONT, fontSize: 30, color: primaryColor, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.06em" }}>→ {textOverlay}</div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

// ── TEMPLATE 3: "BIG IMPACT" — pulsing bg, massive counter, blur-to-focus text ─
const Template3: React.FC<FeatureProps> = ({ textOverlay, caption, primaryColor, secondaryColor, icon }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = secondaryColor === "#FFFFFF" || secondaryColor === "#ffffff" ? primaryColor + "99" : secondaryColor;
  const pulse = interpolate(Math.sin(frame * 0.05), [-1, 1], [0.95, 1.05]);
  const bgEnter = spring({ frame, fps, config: { damping: 200 }, durationInFrames: 14 });
  const numEnter = spring({ frame: frame - 4, fps, config: { damping: 110, stiffness: 80, mass: 0.8 }, durationInFrames: 28 });
  const labelEnter = spring({ frame: frame - 18, fps, config: { damping: 160 }, durationInFrames: 20 });
  const captionEnter = spring({ frame: frame - 28, fps, config: { damping: 180 }, durationInFrames: 18 });
  const statVal = Math.round(interpolate(frame, [8, 52], [0, 10], { extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) }));
  const IconComp = icon ? ICON_MAP[icon] : null;
  const firstSentence = caption.split(/[.!?]/)[0] || caption;

  return (
    <AbsoluteFill style={{ background: `linear-gradient(160deg, #040410 0%, ${primaryColor}1e 45%, ${sec}14 75%, #040410 100%)`, opacity: bgEnter }}>
      {/* Pulsing rings */}
      {[1, 1.6, 2.2].map((scale, i) => (
        <AbsoluteFill key={i} style={{ justifyContent: "center", alignItems: "center", pointerEvents: "none" }}>
          <div style={{ width: 300, height: 300, borderRadius: "50%", border: `1px solid ${primaryColor}${i === 0 ? "33" : i === 1 ? "18" : "0c"}`, transform: `scale(${scale * pulse})`, opacity: interpolate(frame, [0, 20], [0, 1], { extrapolateRight: "clamp" }) }} />
        </AbsoluteFill>
      ))}
      <Particles color={primaryColor} />

      <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", flexDirection: "column", gap: 20 }}>
        {/* Icon */}
        {IconComp && (
          <div style={{ width: 80, height: 80, borderRadius: 24, background: `${primaryColor}22`, border: `1.5px solid ${primaryColor}55`, display: "flex", alignItems: "center", justifyContent: "center", boxShadow: `0 0 40px ${primaryColor}44`, opacity: interpolate(frame, [6, 18], [0, 1], { extrapolateRight: "clamp" }), transform: `scale(${interpolate(frame, [6, 18], [0.4, 1], { extrapolateRight: "clamp" })})` }}>
            <IconComp size={46} color={primaryColor} strokeWidth={1.5} />
          </div>
        )}

        {/* Massive number */}
        <div style={{ display: "flex", alignItems: "flex-start", gap: 4, transform: `scale(${interpolate(numEnter, [0, 1], [0.3, 1])})`, opacity: numEnter }}>
          <div style={{ fontFamily: DISPLAY_FONT, fontSize: 220, fontWeight: 900, color: primaryColor, lineHeight: 0.85, textShadow: `0 0 80px ${primaryColor}66, 0 0 160px ${primaryColor}22` }}>{statVal}</div>
          <div style={{ fontFamily: DISPLAY_FONT, fontSize: 80, fontWeight: 900, color: sec, marginTop: 30 }}>×</div>
        </div>

        {/* Label */}
        <div style={{ fontFamily: DISPLAY_FONT, fontSize: 44, fontWeight: 700, color: "rgba(255,255,255,0.55)", textTransform: "uppercase", letterSpacing: "0.12em", transform: makeTransform([translateY(interpolate(labelEnter, [0, 1], [24, 0]))]), opacity: labelEnter }}>faster with</div>

        {/* Product name */}
        <div style={{ fontFamily: DISPLAY_FONT, fontSize: 76, fontWeight: 900, color: "white", textTransform: "uppercase", textAlign: "center", padding: "0 36px", letterSpacing: "-0.02em", lineHeight: 1.0, transform: makeTransform([translateY(interpolate(labelEnter, [0, 1], [32, 0]))]), opacity: labelEnter }}>{textOverlay}</div>

        {/* Caption card */}
        <div style={{ background: "rgba(255,255,255,0.04)", backdropFilter: "blur(24px)", border: `1px solid ${primaryColor}22`, borderRadius: 24, padding: "20px 36px", maxWidth: "86%", transform: makeTransform([translateY(interpolate(captionEnter, [0, 1], [30, 0]))]), opacity: captionEnter, filter: `blur(${interpolate(captionEnter, [0, 1], [8, 0])}px)` }}>
          <div style={{ fontFamily: BODY_FONT, fontSize: 34, color: "rgba(255,255,255,0.75)", textAlign: "center", lineHeight: 1.5 }}>{firstSentence}</div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

// ── TEMPLATE 4: "SHOWCASE" — hero icon, headline drop, feature pills stagger ───
const Template4: React.FC<FeatureProps> = ({ textOverlay, caption, primaryColor, secondaryColor, icon }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const sec = secondaryColor === "#FFFFFF" || secondaryColor === "#ffffff" ? primaryColor + "99" : secondaryColor;
  const iconEnter = spring({ frame, fps, config: { damping: 110, stiffness: 90, mass: 0.7 }, durationInFrames: 24 });
  const headlineEnter = spring({ frame: frame - 12, fps, config: { damping: 150 }, durationInFrames: 20 });
  const dividerW = interpolate(frame, [20, 46], [0, 1], { extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
  const sentences = caption.split(/(?<=[.!?])\s+/).map(s => s.trim()).filter(s => s.length > 5).slice(0, 4);
  const IconComp = icon ? ICON_MAP[icon] : null;

  // Animated border for the hero icon box
  const borderGlow = interpolate(Math.sin(frame * 0.06), [-1, 1], [0.4, 1.0]);

  return (
    <AbsoluteFill style={{ background: "#040410" }}>
      {/* Layered gradient bg */}
      <AbsoluteFill style={{ background: `linear-gradient(to bottom, ${primaryColor}1a 0%, transparent 35%)`, pointerEvents: "none" }} />
      <AbsoluteFill style={{ background: `linear-gradient(to top, ${sec}12 0%, transparent 40%)`, pointerEvents: "none" }} />
      {/* Dot grid */}
      <AbsoluteFill style={{ backgroundImage: `radial-gradient(${primaryColor}18 1px, transparent 1px)`, backgroundSize: "32px 32px", pointerEvents: "none", opacity: 0.6 }} />
      <Particles color={primaryColor} />

      <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", flexDirection: "column", paddingTop: 0, gap: 0 }}>
        {/* Hero icon */}
        <div style={{
          width: 140, height: 140, borderRadius: 36, marginBottom: 24,
          background: `linear-gradient(135deg, ${primaryColor}33 0%, ${sec}22 100%)`,
          border: `2px solid ${primaryColor}${Math.round(borderGlow * 99).toString(16).padStart(2,"0")}`,
          display: "flex", alignItems: "center", justifyContent: "center",
          boxShadow: `0 0 ${40 * borderGlow}px ${primaryColor}55, 0 0 ${80 * borderGlow}px ${primaryColor}22, inset 0 1px 0 rgba(255,255,255,0.1)`,
          transform: `scale(${interpolate(iconEnter, [0, 1], [0.2, 1])}) rotate(${interpolate(iconEnter, [0, 1], [-20, 0])}deg)`,
          opacity: iconEnter,
        }}>
          {IconComp
            ? <IconComp size={72} color={primaryColor} strokeWidth={1.5} />
            : <div style={{ fontFamily: DISPLAY_FONT, fontSize: 64, fontWeight: 900, color: primaryColor }}>#</div>
          }
        </div>

        {/* Headline */}
        <div style={{ fontFamily: DISPLAY_FONT, fontSize: 72, fontWeight: 900, color: "white", textTransform: "uppercase", textAlign: "center", padding: "0 40px", letterSpacing: "-0.025em", lineHeight: 1.0, marginBottom: 20, transform: makeTransform([translateY(interpolate(headlineEnter, [0, 1], [50, 0]))]), opacity: headlineEnter }}>
          {textOverlay.split(" ").map((w, wi) => (
            <span key={wi} style={{ color: wi === 0 ? primaryColor : "white", marginRight: 12, display: "inline-block" }}>{w}</span>
          ))}
        </div>

        {/* Animated divider */}
        <div style={{ width: `${dividerW * 75}%`, height: 3, background: `linear-gradient(90deg, transparent, ${primaryColor}, ${sec}, transparent)`, borderRadius: 3, marginBottom: 32 }} />

        {/* Feature pills */}
        <div style={{ width: "90%", display: "flex", flexDirection: "column", gap: 14 }}>
          {sentences.map((s, si) => {
            const p = interpolate(frame, [24 + si * 9, 40 + si * 9], [0, 1], { extrapolateRight: "clamp" });
            const isEven = si % 2 === 0;
            return (
              <div key={si} style={{
                display: "flex", alignItems: "center", gap: 18,
                background: isEven ? `linear-gradient(90deg, ${primaryColor}18, transparent)` : "rgba(255,255,255,0.025)",
                border: `1px solid ${isEven ? primaryColor + "44" : "rgba(255,255,255,0.07)"}`,
                borderRadius: 18, padding: "18px 26px",
                opacity: p, transform: `translateX(${interpolate(p, [0, 1], [isEven ? -40 : 40, 0])}px)`,
              }}>
                <div style={{ width: 12, height: 12, borderRadius: "50%", background: isEven ? primaryColor : sec, boxShadow: `0 0 12px ${isEven ? primaryColor : sec}`, flexShrink: 0 }} />
                <div style={{ fontFamily: BODY_FONT, fontSize: 34, color: "rgba(255,255,255,0.85)", lineHeight: 1.4 }}>{s}</div>
              </div>
            );
          })}
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

// ── Main export: picks template based on product name hash + index ────────────────
function hashStr(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (Math.imul(31, h) + s.charCodeAt(i)) | 0;
  return Math.abs(h);
}

export const FeatureInfographic: React.FC<FeatureProps> = (props) => {
  const seed = hashStr(props.textOverlay + props.primaryColor);
  const template = (seed + props.index * 2) % 5;

  // Wrapper guarantees vertical centering regardless of template internals
  const content =
    template === 0 ? <Template0 {...props} /> :
    template === 1 ? <Template1 {...props} /> :
    template === 2 ? <Template2 {...props} /> :
    template === 3 ? <Template3 {...props} /> :
    <Template4 {...props} />;

  return (
    <AbsoluteFill style={{
      justifyContent: "center",
      alignItems: "center",
      // Ensure no child can overflow — clip decorative elements
      overflow: "hidden",
    }}>
      {content}
    </AbsoluteFill>
  );
};
