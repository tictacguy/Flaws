import { createTikTokStyleCaptions, TikTokPage } from "@remotion/captions";
import { fitText } from "@remotion/layout-utils";
import { makeTransform, scale as scaleTransform, translateY } from "@remotion/animation-utils";
import { loadFont as loadOutfit } from "@remotion/google-fonts/Outfit";
import { loadFont as loadPoppins } from "@remotion/google-fonts/Poppins";
import {
  AbsoluteFill, Audio, CalculateMetadataFunction, Easing,
  OffthreadVideo, Sequence, Series,
  interpolate, spring, useCurrentFrame, useVideoConfig,
} from "remotion";
import { z } from "zod";
import { FeatureInfographic } from "./FeatureInfographic";

const { fontFamily: DISPLAY_FONT } = loadOutfit();
const { fontFamily: BODY_FONT } = loadPoppins();
const COMBINE_MS = 900;


export const videoSchema = z.object({
  src: z.string(),
  captions: z.array(z.object({
    text: z.string(), startMs: z.number(), endMs: z.number(),
    timestampMs: z.number(), confidence: z.number(),
  })),
  productName: z.string(),
  tagline: z.string(),
  primaryColor: z.string().default("#2e8b6d"),
  secondaryColor: z.string().default("#37597b"),
  durationInFrames: z.number(),
  scenes: z.array(z.any()).default([]),
  thumbnailUrl: z.string().optional(),
  sfxUrl: z.string().optional(),
});

export type VideoProps = z.infer<typeof videoSchema>;

export const calculateMetadata: CalculateMetadataFunction<VideoProps> = async ({ props }) => ({
  fps: 30, durationInFrames: props.durationInFrames,
});

function isLight(hex: string): boolean {
  const c = hex.replace("#", "");
  const r = parseInt(c.slice(0, 2), 16);
  const g = parseInt(c.slice(2, 4), 16);
  const b = parseInt(c.slice(4, 6), 16);
  return (r * 299 + g * 587 + b * 114) / 1000 > 155;
}

// ── Particles ─────────────────────────────────────────────────────────────────
const Particles: React.FC<{ color: string; count?: number }> = ({ color, count = 12 }) => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{ pointerEvents: "none", overflow: "hidden" }}>
      {Array.from({ length: count }, (_, i) => {
        const x = (i * 137.5) % 100;
        const speed = 0.2 + (i % 4) * 0.12;
        const y = ((frame * speed + i * 30) % 115) - 8;
        const size = 4 + (i % 5) * 3;
        const opacity = interpolate(Math.sin(frame * 0.035 + i * 1.1), [-1, 1], [0.04, 0.18]);
        return (
          <div key={i} style={{
            position: "absolute", left: `${x}%`, top: `${y}%`,
            width: size, height: size, borderRadius: "50%",
            background: color, opacity,
          }} />
        );
      })}
    </AbsoluteFill>
  );
};

// ── Subtitle — pill, never overflows, positioned above TikTok UI ──────────────
const SubtitlePage: React.FC<{ page: TikTokPage; highlightColor: string }> = ({ page, highlightColor }) => {
  const frame = useCurrentFrame();
  const { fps, width } = useVideoConfig();
  const timeInMs = (frame / fps) * 1000;
  const enter = spring({ frame, fps, config: { damping: 200 }, durationInFrames: 5 });
  const fittedText = fitText({
    fontFamily: DISPLAY_FONT, text: page.text,
    withinWidth: width * 0.72, textTransform: "uppercase",
  });
  const fontSize = Math.min(88, Math.max(56, fittedText.fontSize));
  // Pill width = text width + horizontal padding, capped at 78% of screen
  const pillWidth = Math.min(width * 0.78, fittedText.width + 64);

  return (
    <AbsoluteFill style={{ justifyContent: "flex-end", alignItems: "center", paddingBottom: 320 }}>
      <div style={{
        background: "rgba(0,0,0,0.78)", backdropFilter: "blur(20px)",
        borderRadius: 16, paddingTop: 14, paddingBottom: 14,
        paddingLeft: 32, paddingRight: 32,
        width: pillWidth, overflow: "hidden",
        transform: makeTransform([
          scaleTransform(interpolate(enter, [0, 1], [0.92, 1])),
          translateY(interpolate(enter, [0, 1], [20, 0])),
        ]),
        opacity: enter,
      }}>
        <div style={{
          fontSize, fontFamily: DISPLAY_FONT, fontWeight: 800,
          textTransform: "uppercase", textAlign: "center",
          lineHeight: 1.2, letterSpacing: "-0.01em",
          whiteSpace: "nowrap", overflow: "hidden",
        }}>
          {page.tokens.map((t) => {
            const active = (t.fromMs - page.startMs) <= timeInMs && (t.toMs - page.startMs) > timeInMs;
            return (
              <span key={t.fromMs} style={{
                display: "inline", whiteSpace: "pre",
                color: active ? highlightColor : "white",
              }}>
                {t.text}
              </span>
            );
          })}
        </div>
      </div>
    </AbsoluteFill>
  );
};

const SubtitleOverlay: React.FC<{
  captions: VideoProps["captions"]; primaryColor: string; durationInFrames: number;
}> = ({ captions, primaryColor, durationInFrames }) => {
  const { fps } = useVideoConfig();
  const { pages } = createTikTokStyleCaptions({ captions, combineTokensWithinMilliseconds: COMBINE_MS });
  return (
    <>
      {pages.map((page, i) => {
        const next = pages[i + 1] ?? null;
        const from = Math.round((page.startMs / 1000) * fps);
        const endFrame = Math.min(
          next ? Math.round((next.startMs / 1000) * fps) : durationInFrames,
          from + Math.round((COMBINE_MS / 1000) * fps) + 6,
        );
        const dur = endFrame - from;
        if (dur <= 0) return null;
        return (
          <Sequence key={i} from={from} durationInFrames={dur}>
            <SubtitlePage page={page} highlightColor={primaryColor} />
          </Sequence>
        );
      })}
    </>
  );
};

// ── Intro scene — greeting + logo + tagline (merged intro+hook) ─────────────
const IntroScene: React.FC<{
  productName: string; tagline: string;
  primaryColor: string; secondaryColor: string;
  thumbnailUrl?: string; caption: string;
}> = ({ productName, tagline, primaryColor, secondaryColor, thumbnailUrl }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const angle = interpolate(frame, [0, 300], [140, 195], { extrapolateRight: "clamp" });
  const darkSec = secondaryColor === "#FFFFFF" || secondaryColor === "#ffffff"
    ? primaryColor + "99" : secondaryColor;
  const onPrimary = isLight(primaryColor) ? "#111" : "#fff";
  const pillBg = isLight(primaryColor) ? "rgba(0,0,0,0.22)" : "rgba(255,255,255,0.14)";

  const logoEnter = spring({ frame, fps, config: { damping: 120, stiffness: 80 }, durationInFrames: 22 });
  const nameEnter = spring({ frame: frame - 10, fps, config: { damping: 150 }, durationInFrames: 20 });
  const taglineEnter = spring({ frame: frame - 20, fps, config: { damping: 180 }, durationInFrames: 18 });
  return (
    <AbsoluteFill style={{
      background: `linear-gradient(${angle}deg, ${primaryColor} 0%, ${darkSec} 100%)`,
      justifyContent: "center", alignItems: "center", flexDirection: "column", gap: 28,
    }}>
      <Particles color={isLight(primaryColor) ? "#000" : "#fff"} />

      {/* Big logo */}
      <div style={{
        width: 200, height: 200, borderRadius: 44, overflow: "hidden",
        background: "rgba(255,255,255,0.18)", border: "3px solid rgba(255,255,255,0.32)",
        display: "flex", alignItems: "center", justifyContent: "center",
        boxShadow: `0 24px 80px rgba(0,0,0,0.35)`,
        transform: makeTransform([scaleTransform(interpolate(logoEnter, [0, 1], [0.1, 1]))]),
        opacity: logoEnter,
      }}>
        {thumbnailUrl
          ? <img src={thumbnailUrl} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
          : <div style={{ fontFamily: DISPLAY_FONT, fontSize: 88, fontWeight: 900, color: onPrimary }}>
              {productName[0]?.toUpperCase()}
            </div>
        }
      </div>

      {/* Product name */}
      <div style={{
        fontFamily: DISPLAY_FONT, fontSize: 88, fontWeight: 900,
        color: onPrimary, textTransform: "uppercase",
        letterSpacing: "-0.03em", textAlign: "center",
        maxWidth: "82%", lineHeight: 1.0,
        transform: makeTransform([translateY(interpolate(nameEnter, [0, 1], [50, 0]))]),
        opacity: nameEnter,
      }}>
        {productName}
      </div>

      {/* Tagline pill */}
      <div style={{
        background: pillBg, borderRadius: 100,
        paddingTop: 14, paddingBottom: 14, paddingLeft: 36, paddingRight: 36,
        maxWidth: "78%", overflow: "hidden",
        transform: makeTransform([translateY(interpolate(taglineEnter, [0, 1], [24, 0]))]),
        opacity: taglineEnter,
      }}>
        <div style={{
          fontFamily: BODY_FONT, fontSize: 32, fontWeight: 500,
          color: isLight(primaryColor) ? "rgba(0,0,0,0.85)" : "rgba(255,255,255,0.92)",
          textAlign: "center", wordBreak: "break-word",
        }}>
          {tagline}
        </div>
      </div>

    </AbsoluteFill>
  );
};


// ── Meme transition scene — full screen, no crop, no stroke ────────────────────
const MemeTransition: React.FC<{ memePath: string; primaryColor?: string }> = ({ memePath, primaryColor = "#6366F1" }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 200 }, durationInFrames: 8 });
  const imgEnter = spring({ frame: frame - 4, fps, config: { damping: 160, stiffness: 80 }, durationInFrames: 14 });
  const darkSec = primaryColor + "cc";

  return (
    <AbsoluteFill style={{
      background: `linear-gradient(145deg, ${primaryColor} 0%, ${darkSec} 100%)`,
      justifyContent: "center", alignItems: "center",
      opacity: enter,
    }}>
      {/* Meme image — large, no border, no crop */}
      <div style={{
        width: "92%", maxHeight: "80%",
        transform: makeTransform([scaleTransform(interpolate(imgEnter, [0, 1], [0.7, 1]))]),
        opacity: imgEnter,
      }}>
        <img
          src={"http://localhost:19876/" + memePath}
          style={{ width: "100%", height: "auto", objectFit: "contain", display: "block" }}
        />
      </div>
    </AbsoluteFill>
  );
};

// ── Demo scene ────────────────────────────────────────────────────────────────
const DemoScene: React.FC<{ src: string }> = ({ src }) => {
  const frame = useCurrentFrame();
  const enter = spring({ frame, fps: 30, config: { damping: 200 }, durationInFrames: 10 });
  return (
    <AbsoluteFill style={{
      transform: makeTransform([scaleTransform(interpolate(enter, [0, 1], [1.04, 1]))]),
      opacity: enter,
    }}>
      <OffthreadVideo style={{ objectFit: "cover", width: "100%", height: "100%" }} src={src} />
      <AbsoluteFill style={{
        background: "linear-gradient(to bottom, transparent 58%, rgba(0,0,0,0.72) 100%)",
        pointerEvents: "none",
      }} />
    </AbsoluteFill>
  );
};

// ── Media gallery — for physical products ───────────────────────────────────────────────
const MediaGallery: React.FC<{
  images: string[]; primaryColor: string; secondaryColor: string; caption: string;
}> = ({ images, primaryColor, secondaryColor, caption }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const sec = secondaryColor === "#FFFFFF" || secondaryColor === "#ffffff" ? primaryColor + "88" : secondaryColor;

  // Show each image for ~2s, cycling through
  const imgDur = fps * 2;
  const currentIdx = Math.floor(frame / imgDur) % Math.max(images.length, 1);
  const imgProgress = (frame % imgDur) / imgDur;
  const imgEnter = spring({ frame: frame % imgDur, fps, config: { damping: 200 }, durationInFrames: 8 });
  const captionEnter = spring({ frame: frame - 10, fps, config: { damping: 180 }, durationInFrames: 16 });

  return (
    <AbsoluteFill style={{ background: "#080810", justifyContent: "center", alignItems: "center", flexDirection: "column", gap: 24 }}>
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 80% 60% at 50% 40%, ${primaryColor}18 0%, transparent 65%)`, pointerEvents: "none" }} />
      {/* Image */}
      {images.length > 0 && (
        <div style={{
          width: "88%", height: 680, borderRadius: 32, overflow: "hidden",
          border: `2px solid ${primaryColor}44`,
          boxShadow: `0 24px 80px ${primaryColor}33`,
          transform: makeTransform([scaleTransform(interpolate(imgEnter, [0, 1], [0.95, 1]))]),
          opacity: imgEnter,
        }}>
          <img
            src={`http://localhost:19876/${images[currentIdx]}`}
            style={{ width: "100%", height: "100%", objectFit: "cover" }}
          />
        </div>
      )}
      {/* Dot indicators */}
      {images.length > 1 && (
        <div style={{ display: "flex", gap: 12 }}>
          {images.map((_, i) => (
            <div key={i} style={{
              width: i === currentIdx ? 28 : 10, height: 10, borderRadius: 5,
              background: i === currentIdx ? primaryColor : "rgba(255,255,255,0.25)",
              transition: "width 0.3s",
            }} />
          ))}
        </div>
      )}
      {/* Caption */}
      <div style={{
        background: "rgba(0,0,0,0.6)", backdropFilter: "blur(16px)",
        borderRadius: 16, paddingTop: 14, paddingBottom: 14, paddingLeft: 32, paddingRight: 32,
        maxWidth: "86%",
        transform: makeTransform([translateY(interpolate(captionEnter, [0, 1], [20, 0]))]),
        opacity: captionEnter,
      }}>
        <div style={{ fontFamily: BODY_FONT, fontSize: 36, color: "rgba(255,255,255,0.85)", textAlign: "center", lineHeight: 1.4 }}>
          {caption}
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ── Outro scene — Flaws branding ───────────────────────────────────────────────
const OutroScene: React.FC<{ primaryColor: string; sfxUrl?: string }> = ({ primaryColor, sfxUrl }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const bgEnter = spring({ frame, fps, config: { damping: 200 }, durationInFrames: 10 });
  const logoEnter = spring({ frame: frame - 8, fps, config: { damping: 140, stiffness: 80 }, durationInFrames: 20 });
  const textEnter = spring({ frame: frame - 18, fps, config: { damping: 160 }, durationInFrames: 18 });
  const followEnter = spring({ frame: frame - 28, fps, config: { damping: 180 }, durationInFrames: 16 });

  return (
    <AbsoluteFill style={{ backgroundColor: "#080810", justifyContent: "center", alignItems: "center", flexDirection: "column", gap: 32 }}>
      {/* SFX plays at start of outro */}
      {sfxUrl && <Audio src={sfxUrl} volume={0.7} />}

      {/* Background image */}
      <AbsoluteFill style={{ opacity: interpolate(bgEnter, [0, 1], [0, 0.35]) }}>
        <img src="http://localhost:19876/flaws_background.png"
          style={{ width: "100%", height: "100%", objectFit: "cover" }} />
      </AbsoluteFill>

      {/* Radial glow */}
      <AbsoluteFill style={{
        background: `radial-gradient(ellipse 70% 50% at 50% 50%, ${primaryColor}22 0%, transparent 70%)`,
        pointerEvents: "none",
      }} />

      {/* Flaws logo */}
      <div style={{
        width: 120, height: 120,
        transform: makeTransform([scaleTransform(interpolate(logoEnter, [0, 1], [0.2, 1]))]),
        opacity: logoEnter,
      }}>
        <img src="http://localhost:19876/flaws_logo.svg"
          style={{ width: "100%", height: "100%", objectFit: "contain", filter: "brightness(0) invert(1)" }} />
      </div>

      {/* Thanks text */}
      <div style={{
        fontFamily: DISPLAY_FONT, fontSize: 72, fontWeight: 900,
        color: "white", textTransform: "uppercase", textAlign: "center",
        letterSpacing: "-0.02em",
        transform: makeTransform([translateY(interpolate(textEnter, [0, 1], [40, 0]))]),
        opacity: textEnter,
      }}>
        Thanks fellas!
      </div>

      {/* Follow pill */}
      <div style={{
        background: `${primaryColor}33`,
        border: `1.5px solid ${primaryColor}88`,
        borderRadius: 100,
        paddingTop: 14, paddingBottom: 14, paddingLeft: 40, paddingRight: 40,
        transform: makeTransform([translateY(interpolate(followEnter, [0, 1], [24, 0]))]),
        opacity: followEnter,
      }}>
        <div style={{ fontFamily: BODY_FONT, fontSize: 32, fontWeight: 600, color: primaryColor }}>
          Follow @ToolsWhisper for daily reviews
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ── Main composition ──────────────────────────────────────────────────────────
export const VideoComposition: React.FC<VideoProps> = ({
  src, captions, productName, tagline,
  primaryColor, secondaryColor, durationInFrames, scenes, thumbnailUrl, sfxUrl,
}) => {
  const { fps } = useVideoConfig();
  const safeScenes = (scenes ?? []).filter((s) => s.type !== "cta");
  let featureIndex = 0;

  return (
    <AbsoluteFill style={{ backgroundColor: "#080810" }}>
      <Series>
        {safeScenes.map((scene) => {
          const dur = Math.round((scene.duration_s ?? 5) * fps);

          if (scene.type === "intro") {
            return (
              <Series.Sequence key={scene.id} durationInFrames={dur}>
                <IntroScene
                  productName={productName}
                  tagline={tagline}
                  primaryColor={primaryColor}
                  secondaryColor={secondaryColor}
                  thumbnailUrl={thumbnailUrl}
                  caption={scene.caption ?? ""}
                />
              </Series.Sequence>
            );
          }

          if (scene.type === "meme_transition") {
            return (
              <Series.Sequence key={scene.id} durationInFrames={dur}>
                <MemeTransition
                  memePath={scene.meme_path ?? "meme_intro.png"}
                  primaryColor={primaryColor}
                />
              </Series.Sequence>
            );
          }

          if (scene.type === "demo") {
            return (
              <Series.Sequence key={scene.id} durationInFrames={dur}>
                <DemoScene src={src} />
              </Series.Sequence>
            );
          }
          if (scene.type === "video_clip") {
            return (
              <Series.Sequence key={scene.id} durationInFrames={dur}>
                <DemoScene src={scene.clip_url ?? src} />
              </Series.Sequence>
            );
          }
          if (scene.type === "media_gallery") {
            return (
              <Series.Sequence key={scene.id} durationInFrames={dur}>
                <MediaGallery
                  images={scene.images ?? []}
                  primaryColor={primaryColor}
                  secondaryColor={secondaryColor}
                  caption={scene.caption ?? ""}
                />
              </Series.Sequence>
            );
          }

          if (scene.type === "outro") {
            return (
              <Series.Sequence key={scene.id} durationInFrames={dur}>
                <OutroScene primaryColor={primaryColor} sfxUrl={sfxUrl} />
              </Series.Sequence>
            );
          }
          const idx = featureIndex++;
          return (
            <Series.Sequence key={scene.id} durationInFrames={dur}>
              <FeatureInfographic
                textOverlay={scene.text_overlay ?? ""}
                caption={scene.caption ?? ""}
                primaryColor={primaryColor}
                secondaryColor={secondaryColor}
                icon={scene.icon}
                index={idx}
              />
            </Series.Sequence>
          );
        })}
      </Series>
      <SubtitleOverlay captions={captions} primaryColor={primaryColor} durationInFrames={durationInFrames} />
    </AbsoluteFill>
  );
};
