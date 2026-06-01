import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig, Easing } from "remotion";
import { makeTransform, scale as scaleTransform, translateY, rotate } from "@remotion/animation-utils";
import { loadFont as loadOutfit } from "@remotion/google-fonts/Outfit";
import { loadFont as loadPoppins } from "@remotion/google-fonts/Poppins";
import { Mic, FileText, Search, Zap, Shield, Brain, Video, Globe, Lock, Cpu, Star, CheckCircle, Sparkles, Clock, Database, Eye, Download, Layers, Wand2 } from "lucide-react";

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

const IconMap = {
  Mic,
  FileText,
  Search,
  Zap,
  Shield,
  Brain,
  Video,
  Globe,
  Lock,
  Cpu,
  Star,
  CheckCircle,
  Sparkles,
  Clock,
  Database,
  Eye,
  Download,
  Layers,
  Wand2,
};

const Particle = ({ frame, index, primaryColor }) => {
  const speed = 0.8 + Math.random() * 0.4;
  const y = ((frame * speed + index * 30) % 115) - 8;
  const opacity = 0.4 + 0.3 * Math.sin(frame * 0.1 + index);
  const size = 4 + Math.random() * 6;
  return (
    <div
      style={{
        position: "absolute",
        width: size,
        height: size,
        borderRadius: "50%",
        backgroundColor: primaryColor,
        opacity,
        top: `${y}%`,
        left: `${Math.random() * 100}%`,
      }}
    />
  );
};

const RadialGlow = ({ primaryColor }) => {
  return (
    <div
      style={{
        position: "absolute",
        width: "100%",
        height: "100%",
        background: `radial-gradient(circle at 10% 10%, ${primaryColor}22 0%, transparent 50%)`,
      }}
    />
  );
};

export const FeatureInfographic: React.FC<FeatureProps> = ({
  textOverlay,
  caption,
  primaryColor,
  secondaryColor,
  icon,
  index,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const layout = index % 3;
  const Icon = icon ? IconMap[icon] : null;

  // Layout 0: STAT CARD
  if (layout === 0) {
    const accentLineWidth = interpolate(frame, [20, 50], [0, 240], {
      extrapolateRight: "clamp",
      easing: Easing.out(Easing.cubic),
    });
    const counter = interpolate(frame, [20, 55], [0, 95], {
      extrapolateRight: "clamp",
      easing: Easing.out(Easing.quad),
    });
    const bullet1Y = spring({ frame: frame - 30, fps, config: { damping: 140, stiffness: 90 }, durationInFrames: 22 });
    const bullet2Y = spring({ frame: frame - 40, fps, config: { damping: 140, stiffness: 90 }, durationInFrames: 22 });

    return (
      <AbsoluteFill style={{ backgroundColor: "#080810", justifyContent: "center", alignItems: "center" }}>
        <RadialGlow primaryColor={primaryColor} />
        {[...Array(10)].map((_, i) => (
          <Particle key={i} frame={frame} index={i} primaryColor={primaryColor} />
        ))}
        <div
          style={{
            width: "86%",
            background: "rgba(255, 255, 255, 0.05)",
            backdropFilter: "blur(10px)",
            borderRadius: 24,
            padding: 40,
            border: `1px solid ${primaryColor}22`,
          }}
        >
          <div
            style={{
              width: accentLineWidth,
              height: 4,
              background: `linear-gradient(90deg, ${primaryColor}, ${secondaryColor})`,
              marginBottom: 24,
              borderRadius: 2,
            }}
          />
          <div style={{ display: "flex", alignItems: "center", gap: 24, marginBottom: 32 }}>
            {Icon && (
              <div
                style={{
                  width: 72,
                  height: 72,
                  background: `linear-gradient(135deg, ${primaryColor}, ${secondaryColor})`,
                  borderRadius: 16,
                  display: "flex",
                  justifyContent: "center",
                  alignItems: "center",
                }}
              >
                <Icon size={36} color="white" />
              </div>
            )}
            <h1
              style={{
                fontFamily: DISPLAY_FONT,
                fontSize: 72,
                fontWeight: 700,
                color: "white",
                margin: 0,
              }}
            >
              {textOverlay}
            </h1>
          </div>
          <div
            style={{
              width: "100%",
              height: 2,
              background: `linear-gradient(90deg, transparent, ${primaryColor}33, transparent)`,
              margin: "24px 0",
            }}
          />
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div
              style={{
                transform: `translateY(${bullet1Y}px)`,
                opacity: bullet1Y > 0 ? 1 : 0,
                fontFamily: BODY_FONT,
                fontSize: 40,
                color: "white",
                display: "flex",
                alignItems: "center",
                gap: 12,
              }}
            >
              <CheckCircle size={28} color={primaryColor} />
              <span>Instant voice responses</span>
            </div>
            <div
              style={{
                transform: `translateY(${bullet2Y}px)`,
                opacity: bullet2Y > 0 ? 1 : 0,
                fontFamily: BODY_FONT,
                fontSize: 40,
                color: "white",
                display: "flex",
                alignItems: "center",
                gap: 12,
              }}
            >
              <CheckCircle size={28} color={primaryColor} />
              <span>CRM data integration</span>
            </div>
          </div>
          <div style={{ marginTop: 40 }}>
            <div
              style={{
                fontFamily: BODY_FONT,
                fontSize: 32,
                color: "#aaa",
                marginBottom: 8,
              }}
            >
              EFFICIENCY
            </div>
            <div
              style={{
                fontFamily: DISPLAY_FONT,
                fontSize: 80,
                fontWeight: 700,
                color: "white",
                marginBottom: 16,
              }}
            >
              {Math.round(counter)}%
            </div>
            <div
              style={{
                width: "100%",
                height: 8,
                background: "#222",
                borderRadius: 4,
                overflow: "hidden",
              }}
            >
              <div
                style={{
                  width: `${counter}%`,
                  height: "100%",
                  background: `linear-gradient(90deg, ${primaryColor}, ${secondaryColor})`,
                  transition: "width 0.3s ease",
                }}
              />
            </div>
          </div>
        </div>
      </AbsoluteFill>
    );
  }

  // Layout 1: BEFORE/AFTER COMPARISON
  if (layout === 1) {
    const headlineY = spring({ frame: frame - 10, fps, config: { damping: 140, stiffness: 90 }, durationInFrames: 22 });
    const beforeY = spring({ frame: frame - 20, fps, config: { damping: 140, stiffness: 90 }, durationInFrames: 22 });
    const afterY = spring({ frame: frame - 30, fps, config: { damping: 140, stiffness: 90 }, durationInFrames: 22 });

    return (
      <AbsoluteFill style={{ backgroundColor: "#080810", justifyContent: "center", alignItems: "center" }}>
        <RadialGlow primaryColor={primaryColor} />
        {[...Array(10)].map((_, i) => (
          <Particle key={i} frame={frame} index={i} primaryColor={primaryColor} />
        ))}
        <div style={{ width: "86%", display: "flex", flexDirection: "column", alignItems: "center" }}>
          <h1
            style={{
              fontFamily: DISPLAY_FONT,
              fontSize: 72,
              fontWeight: 700,
              color: "white",
              margin: 0,
              marginBottom: 40,
              transform: `translateY(${headlineY}px)`,
              opacity: headlineY > 0 ? 1 : 0,
            }}
          >
            {textOverlay}
          </h1>
          <div
            style={{
              width: "100%",
              background: "#ff444422",
              border: `1px solid #ff444433`,
              borderRadius: 16,
              padding: 32,
              marginBottom: 24,
              transform: `translateY(${beforeY}px)`,
              opacity: beforeY > 0 ? 1 : 0,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 16, marginBottom: 16 }}>
              <Clock size={40} color="#ff4444" />
              <span
                style={{
                  fontFamily: DISPLAY_FONT,
                  fontSize: 40,
                  fontWeight: 600,
                  color: "#ff4444",
                }}
              >
                BEFORE
              </span>
            </div>
            <p
              style={{
                fontFamily: BODY_FONT,
                fontSize: 40,
                color: "white",
                margin: 0,
              }}
            >
              Manual note-taking and follow-ups
            </p>
          </div>
          <div
            style={{
              fontFamily: DISPLAY_FONT,
              fontSize: 64,
              fontWeight: 700,
              color: "#333",
              margin: "16px 0",
            }}
          >
            VS
          </div>
          <div
            style={{
              width: "100%",
              background: "#00aa0022",
              border: `1px solid #00aa0033`,
              borderRadius: 16,
              padding: 32,
              transform: `translateY(${afterY}px)`,
              opacity: afterY > 0 ? 1 : 0,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 16, marginBottom: 16 }}>
              <CheckCircle size={40} color="#00aa00" />
              <span
                style={{
                  fontFamily: DISPLAY_FONT,
                  fontSize: 40,
                  fontWeight: 600,
                  color: "#00aa00",
                }}
              >
                AFTER
              </span>
            </div>
            <p
              style={{
                fontFamily: BODY_FONT,
                fontSize: 40,
                color: "white",
                margin: 0,
              }}
            >
              {caption}
            </p>
          </div>
        </div>
      </AbsoluteFill>
    );
  }

  // Layout 2: STEP FLOW
  if (layout === 2) {
    const lineHeight = interpolate(frame, [30, 55], [0, 100], {
      extrapolateRight: "clamp",
      easing: Easing.out(Easing.cubic),
    });
    const step1Y = spring({ frame: frame - 20, fps, config: { damping: 140, stiffness: 90 }, durationInFrames: 22 });
    const step2Y = spring({ frame: frame - 30, fps, config: { damping: 140, stiffness: 90 }, durationInFrames: 22 });
    const step3Y = spring({ frame: frame - 40, fps, config: { damping: 140, stiffness: 90 }, durationInFrames: 22 });
    const resultY = spring({ frame: frame - 50, fps, config: { damping: 140, stiffness: 90 }, durationInFrames: 22 });

    return (
      <AbsoluteFill style={{ backgroundColor: "#080810", justifyContent: "center", alignItems: "center" }}>
        <RadialGlow primaryColor={primaryColor} />
        {[...Array(10)].map((_, i) => (
          <Particle key={i} frame={frame} index={i} primaryColor={primaryColor} />
        ))}
        <div style={{ width: "86%", display: "flex", flexDirection: "column", alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 24, marginBottom: 40 }}>
            {Icon && (
              <div
                style={{
                  width: 72,
                  height: 72,
                  background: `linear-gradient(135deg, ${primaryColor}, ${secondaryColor})`,
                  borderRadius: 16,
                  display: "flex",
                  justifyContent: "center",
                  alignItems: "center",
                }}
              >
                <Icon size={36} color="white" />
              </div>
            )}
            <h1
              style={{
                fontFamily: DISPLAY_FONT,
                fontSize: 72,
                fontWeight: 700,
                color: "white",
                margin: 0,
              }}
            >
              {textOverlay}
            </h1>
          </div>
          <div style={{ width: "100%", position: "relative", display: "flex", flexDirection: "column", gap: 32 }}>
            <div
              style={{
                position: "absolute",
                left: 32,
                top: 0,
                width: 4,
                height: `${lineHeight}%`,
                background: `linear-gradient(180deg, ${primaryColor}, ${secondaryColor})`,
                borderRadius: 2,
              }}
            />
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 24,
                transform: `translateY(${step1Y}px)`,
                opacity: step1Y > 0 ? 1 : 0,
              }}
            >
              <div
                style={{
                  width: 64,
                  height: 64,
                  background: primaryColor,
                  borderRadius: "50%",
                  display: "flex",
                  justifyContent: "center",
                  alignItems: "center",
                  fontFamily: DISPLAY_FONT,
                  fontSize: 32,
                  fontWeight: 700,
                  color: "white",
                }}
              >
                1
              </div>
              <p
                style={{
                  fontFamily: BODY_FONT,
                  fontSize: 40,
                  color: "white",
                  margin: 0,
                }}
              >
                Voice command received
              </p>
            </div>
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 24,
                transform: `translateY(${step2Y}px)`,
                opacity: step2Y > 0 ? 1 : 0,
              }}
            >
              <div
                style={{
                  width: 64,
                  height: 64,
                  background: primaryColor,
                  borderRadius: "50%",
                  display: "flex",
                  justifyContent: "center",
                  alignItems: "center",
                  fontFamily: DISPLAY_FONT,
                  fontSize: 32,
                  fontWeight: 700,
                  color: "white",
                }}
              >
                2
              </div>
              <p
                style={{
                  fontFamily: BODY_FONT,
                  fontSize: 40,
                  color: "white",
                  margin: 0,
                }}
              >
                CRM data processed
              </p>
            </div>
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 24,
                transform: `translateY(${step3Y}px)`,
                opacity: step3Y > 0 ? 1 : 0,
              }}
            >
              <div
                style={{
                  width: 64,
                  height: 64,
                  background: primaryColor,
                  borderRadius: "50%",
                  display: "flex",
                  justifyContent: "center",
                  alignItems: "center",
                  fontFamily: DISPLAY_FONT,
                  fontSize: 32,
                  fontWeight: 700,
                  color: "white",
                }}
              >
                3
              </div>
              <p
                style={{
                  fontFamily: BODY_FONT,
                  fontSize: 40,
                  color: "white",
                  margin: 0,
                }}
              >
                Action executed
              </p>
            </div>
          </div>
          <div
            style={{
              marginTop: 40,
              transform: `translateY(${resultY}px)`,
              opacity: resultY > 0 ? 1 : 0,
            }}
          >
            <div
              style={{
                background: primaryColor,
                color: "white",
                padding: "16px 32px",
                borderRadius: 24,
                fontFamily: DISPLAY_FONT,
                fontSize: 32,
                fontWeight: 600,
              }}
            >
              {caption}
            </div>
          </div>
        </div>
      </AbsoluteFill>
    );
  }

  return null;
};