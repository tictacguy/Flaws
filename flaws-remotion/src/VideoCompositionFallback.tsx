import { fitText } from "@remotion/layout-utils";
import { makeTransform, scale as scaleTransform, translateY } from "@remotion/animation-utils";
import { loadFont as loadOutfit } from "@remotion/google-fonts/Outfit";
import { loadFont as loadPoppins } from "@remotion/google-fonts/Poppins";
import {
  Brain, Cpu, Database, Layers, Mic, Rocket, Shield,
  Target, TrendingUp, Users, Zap,
} from "lucide-react";
import {
  AbsoluteFill, Audio, CalculateMetadataFunction, Easing,
  OffthreadVideo, Sequence, Series,
  interpolate, spring, useCurrentFrame, useVideoConfig,
} from "remotion";
import { z } from "zod";
import { FeatureInfographic } from "./FeatureInfographic";

const { fontFamily: DISPLAY_FONT } = loadOutfit("normal", { weights: ["700", "800", "900"], subsets: ["latin"] });
const { fontFamily: BODY_FONT } = loadPoppins("normal", { weights: ["400", "500", "600"], subsets: ["latin"] });

// TikTok safe zone (5% crop each side)
const SH = 60;  // horizontal
const SV = 100; // vertical

// ── Caption page builder — splits on sentence boundaries (no leading space = new page) ──────
type CaptionToken = { text: string; startMs: number; endMs: number; timestampMs: number; confidence: number };
type SubPage = { startMs: number; endMs: number; tokens: { text: string; fromMs: number; toMs: number }[] };

function buildPages(captions: CaptionToken[]): SubPage[] {
  const pages: SubPage[] = [];
  let current: SubPage | null = null;
  for (const cap of captions) {
    const isNew = !cap.text.startsWith(' ');
    if (isNew || !current) {
      if (current) pages.push(current);
      current = { startMs: cap.startMs, endMs: cap.endMs, tokens: [{ text: cap.text, fromMs: cap.startMs, toMs: cap.endMs }] };
    } else {
      current.tokens.push({ text: cap.text, fromMs: cap.startMs, toMs: cap.endMs });
      current.endMs = cap.endMs;
    }
  }
  if (current) pages.push(current);
  return pages;
}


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
  signoffUrl: z.string().optional(),
  isProductOfDay: z.boolean().optional().default(false),
  faahMoments: z.array(z.number()).optional().default([]),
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

// ── Subtitle — pill, positioned above TikTok UI ──────────────────────────────
const SubtitlePage: React.FC<{ page: SubPage; highlightColor: string; pageStartFrame: number }> = ({ page, highlightColor, pageStartFrame }) => {
  const frame = useCurrentFrame();
  const { fps, width } = useVideoConfig();
  const timeInMs = ((frame + pageStartFrame) / fps) * 1000;
  const pageText = page.tokens.map(t => t.text).join('');

  const enter = spring({ frame, fps, config: { damping: 200 }, durationInFrames: 5 });

  const fittedText = fitText({
    fontFamily: DISPLAY_FONT, text: pageText,
    withinWidth: width * 0.82, textTransform: "uppercase",
  });
  const fontSize = Math.min(72, Math.max(36, fittedText.fontSize));

  return (
    <AbsoluteFill style={{ justifyContent: "flex-end", alignItems: "center", paddingBottom: 380 }}>
      <div style={{
        background: "rgba(0,0,0,0.82)", backdropFilter: "blur(20px)",
        borderRadius: 16, paddingTop: 14, paddingBottom: 14,
        paddingLeft: 28, paddingRight: 28,
        maxWidth: `calc(100% - ${SH * 2}px)`,
        transform: makeTransform([
          scaleTransform(interpolate(enter, [0, 1], [0.92, 1])),
          translateY(interpolate(enter, [0, 1], [20, 0])),
        ]),
        opacity: enter,
      }}>
        <div style={{
          fontSize, fontFamily: DISPLAY_FONT, fontWeight: 800,
          textTransform: "uppercase", textAlign: "center",
          lineHeight: 1.25, letterSpacing: "-0.01em",
          wordBreak: "break-word", whiteSpace: "pre-wrap",
        }}>
          {page.tokens.map((t, ti) => {
            const active = t.fromMs <= timeInMs && t.toMs > timeInMs;
            const wordProgress = active
              ? Math.min(1, (timeInMs - t.fromMs) / Math.max(1, t.toMs - t.fromMs))
              : 0;
            const slideX = active ? interpolate(wordProgress, [0, 0.3], [6, 0], { extrapolateRight: "clamp" }) : 0;
            const wordScale = active ? interpolate(wordProgress, [0, 0.25], [0.88, 1.0], { extrapolateRight: "clamp" }) : 1.0;
            return (
              <span key={ti} style={{
                display: "inline-block",
                whiteSpace: "pre",
                color: active ? highlightColor : "white",
                transform: `translateX(${slideX}px) scale(${wordScale})`,
                transition: "color 0.05s ease",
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
  const pages = buildPages(captions);
  return (
    <>
      {pages.map((page, i) => {
        const next = pages[i + 1] ?? null;
        const from = Math.round((page.startMs / 1000) * fps);
        // End frame: when next page starts, OR 400ms after last token ends
        const lastEnd = page.tokens[page.tokens.length - 1]?.toMs ?? page.endMs;
        const naturalEnd = Math.round(((lastEnd + 400) / 1000) * fps);
        const endFrame = next
          ? Math.min(naturalEnd, Math.round((next.startMs / 1000) * fps))
          : Math.min(naturalEnd, durationInFrames);
        const dur = endFrame - from;
        if (dur <= 0) return null;
        return (
          <Sequence key={i} from={from} durationInFrames={dur}>
            <SubtitlePage page={page} highlightColor={primaryColor} pageStartFrame={from} />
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
  isProductOfDay?: boolean;
}> = ({ productName, tagline, primaryColor, secondaryColor, thumbnailUrl, isProductOfDay }) => {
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
  const badgeEnter = spring({ frame: frame - 28, fps, config: { damping: 160 }, durationInFrames: 18 });

  return (
    <AbsoluteFill style={{
      background: `linear-gradient(${angle}deg, ${primaryColor} 0%, ${darkSec} 100%)`,
      justifyContent: "center", alignItems: "center", flexDirection: "column", gap: 28,
      paddingLeft: SH, paddingRight: SH, paddingTop: SV, paddingBottom: SV,
    }}>
      <Particles color={isLight(primaryColor) ? "#000" : "#fff"} />

      {/* Product of the Day badge — only for rank 1 */}
      {isProductOfDay && (
        <div style={{
          transform: makeTransform([scaleTransform(interpolate(badgeEnter, [0, 1], [0.5, 1]))]),
          opacity: badgeEnter,
          width: 320,
          background: "rgba(0,0,0,0.55)",
          backdropFilter: "blur(16px)",
          borderRadius: 20,
          padding: "12px 20px",
          boxShadow: "0 4px 24px rgba(0,0,0,0.4), inset 0 1px 0 rgba(255,255,255,0.08)",
        }}>
          <img
            src="http://localhost:19876/product_of_the_day.svg"
            style={{ width: "100%", height: "auto", objectFit: "contain", display: "block", filter: "brightness(0) invert(1)" }}
          />
        </div>
      )}

      {/* Big logo */}
      <div style={{
        width: isProductOfDay ? 160 : 200,
        height: isProductOfDay ? 160 : 200,
        borderRadius: 44, overflow: "hidden",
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
        fontFamily: DISPLAY_FONT, fontSize: isProductOfDay ? 72 : 88, fontWeight: 900,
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


// ── Meme transition — explosion entrance, supports PNG/GIF/video ────────────────
const MemeTransition: React.FC<{
  memePath?: string | null;
  gifUrl?: string | null;
  clipUrl?: string | null;
  primaryColor?: string;
}> = ({ memePath, gifUrl, clipUrl, primaryColor = "#6366F1" }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Explosion: fast scale overshoot then settle
  const explode = spring({ frame, fps, config: { damping: 80, stiffness: 400, mass: 0.6 }, durationInFrames: 12 });
  const settle = spring({ frame: frame - 4, fps, config: { damping: 200 }, durationInFrames: 16 });
  const mediaScale = interpolate(explode, [0, 1], [0.2, 1.08]) * interpolate(settle, [0, 1], [1, 0.96]);

  // Shockwave rings that emanate outward on entry
  const ring1 = interpolate(frame, [0, 20], [0, 1.8], { extrapolateRight: "clamp", easing: Easing.out(Easing.quad) });
  const ring2 = interpolate(frame, [4, 24], [0, 1.8], { extrapolateRight: "clamp", easing: Easing.out(Easing.quad) });
  const ring1Opacity = interpolate(frame, [0, 20], [0.6, 0], { extrapolateRight: "clamp" });
  const ring2Opacity = interpolate(frame, [4, 24], [0.4, 0], { extrapolateRight: "clamp" });

  // Pick media: prefer clip > gif > png
  const hasClip = Boolean(clipUrl);
  const hasGif = Boolean(gifUrl);
  const hasPng = Boolean(memePath);
  const darkSec = primaryColor + "bb";

  return (
    <AbsoluteFill style={{
      background: `linear-gradient(145deg, ${primaryColor} 0%, ${darkSec} 100%)`,
      justifyContent: "center", alignItems: "center",
      opacity: interpolate(frame, [0, 5], [0, 1], { extrapolateRight: "clamp" }),
    }}>
      {/* Shockwave rings */}
      <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", pointerEvents: "none" }}>
        <div style={{
          width: 600, height: 600, borderRadius: "50%",
          border: `4px solid rgba(255,255,255,0.5)`,
          transform: `scale(${ring1})`, opacity: ring1Opacity, position: "absolute",
        }} />
        <div style={{
          width: 600, height: 600, borderRadius: "50%",
          border: `3px solid rgba(255,255,255,0.3)`,
          transform: `scale(${ring2})`, opacity: ring2Opacity, position: "absolute",
        }} />
      </AbsoluteFill>

      {/* Media content with explosion scale */}
      <div style={{
        width: `calc(100% - ${SH * 2}px)`, maxHeight: `calc(100% - ${SV * 2}px)`,
        transform: `scale(${mediaScale})`,
        display: "flex", justifyContent: "center", alignItems: "center",
      }}>
        {(hasClip || hasGif) && (
          <OffthreadVideo
            src={"http://localhost:19876/" + (clipUrl ?? gifUrl ?? "")}
            style={{ width: "100%", height: "auto", objectFit: "contain", borderRadius: 20 }}
            muted
          />
        )}
        {!hasClip && !hasGif && hasPng && (
          <img
            src={"http://localhost:19876/" + memePath}
            style={{ width: "100%", height: "auto", objectFit: "contain", display: "block" }}
          />
        )}
      </div>
    </AbsoluteFill>
  );
};

// ── Demo scene ────────────────────────────────────────────────────────────────
const DemoScene: React.FC<{ src: string }> = ({ src }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 200 }, durationInFrames: 3 });
  return (
    <AbsoluteFill style={{
      transform: makeTransform([scaleTransform(interpolate(enter, [0, 1], [1.04, 1]))]),
      opacity: enter,
    }}>
      <OffthreadVideo
        style={{ objectFit: "cover", width: "100%", height: "100%" }}
        src={src}
      />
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



// ── PH Media Scene — 3 images, pills left bottom-of-blur zone, image centered ────────
const PHMediaScene: React.FC<{
  mediaType: string;
  mediaUrl?: string;
  images: string[];
  primaryColor: string;
  votesCount?: number;
  commentsCount?: number;
  topics?: string[];
}> = ({ images, primaryColor, votesCount, commentsCount, topics }) => {
  const frame = useCurrentFrame();
  const { fps, height } = useVideoConfig();

  // Show 3 images
  const displayImages = images.slice(0, 5); // show all 5
  const imgDur = fps * 4; // 4s per image
  const totalDur = displayImages.length * imgDur;
  // Don't clamp — let last image hold
  const currentIdx = Math.min(Math.floor(frame / imgDur), displayImages.length - 1);
  const imgFrame = frame % imgDur;
  // Cross-dissolve: new image fades IN over the previous (no black gap)
  const crossfade = Math.min(1, imgFrame / (fps * 0.4)); // 0.4s fade in
  const prevIdx = Math.max(0, currentIdx - 1);
  const isFirstFrame = frame < imgDur; // first image, no previous
  const statsEnter = spring({ frame: frame - 5, fps, config: { damping: 140, stiffness: 100 }, durationInFrames: 16 });

  const topicIcon = (topic: string) => {
    const t = topic.toLowerCase();
    if (t.includes('ai') || t.includes('machine') || t.includes('intelligence')) return <Brain size={22} color="white" strokeWidth={1.8} />;
    if (t.includes('sales') || t.includes('revenue') || t.includes('fund')) return <TrendingUp size={22} color="white" strokeWidth={1.8} />;
    if (t.includes('team') || t.includes('collab') || t.includes('recruit')) return <Users size={22} color="white" strokeWidth={1.8} />;
    if (t.includes('product') || t.includes('design') || t.includes('ux')) return <Layers size={22} color="white" strokeWidth={1.8} />;
    if (t.includes('marketing') || t.includes('social') || t.includes('content')) return <Rocket size={22} color="white" strokeWidth={1.8} />;
    if (t.includes('data') || t.includes('analytic') || t.includes('report')) return <Database size={22} color="white" strokeWidth={1.8} />;
    if (t.includes('automat') || t.includes('workflow') || t.includes('no-code')) return <Zap size={22} color="white" strokeWidth={1.8} />;
    if (t.includes('security') || t.includes('privacy')) return <Shield size={22} color="white" strokeWidth={1.8} />;
    if (t.includes('developer') || t.includes('api') || t.includes('code')) return <Cpu size={22} color="white" strokeWidth={1.8} />;
    return <Target size={22} color="white" strokeWidth={1.8} />;
  };

  const currentSrc = displayImages[currentIdx] ?? "";
  if (!currentSrc) return null;

  return (
    <AbsoluteFill style={{ background: "#000", overflow: "hidden" }}>
      {/* Blurred background layer */}
      <div style={{ position: "absolute", inset: 0, filter: "blur(40px)", transform: "scale(1.25)" }}>
        <img src={currentSrc} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
      </div>
      <div style={{ position: "absolute", inset: 0, background: "rgba(0,0,0,0.48)" }} />

      {/* Image — vertically centered, cross-dissolve between slides */}
      <AbsoluteFill style={{ justifyContent: "center", alignItems: "center" }}>
        {/* Previous image — fades out */}
        {!isFirstFrame && (
          <div style={{ position: "absolute", width: "100%", opacity: 1 - crossfade }}>
            <img src={displayImages[prevIdx]} style={{ width: "100%", height: "auto", objectFit: "contain", display: "block" }} />
          </div>
        )}
        {/* Current image — fades in */}
        <div style={{ width: "100%", opacity: isFirstFrame ? 1 : crossfade }}>
          <img src={displayImages[currentIdx]} style={{ width: "100%", height: "auto", objectFit: "contain", display: "block" }} />
        </div>
      </AbsoluteFill>

      {/* Pills — absolute, left side, just above the image top edge */}
      <div style={{
        position: "absolute", bottom: 1360, left: SH,
        display: "flex", flexDirection: "column", gap: 12, alignItems: "flex-start",
        transform: `translateY(${interpolate(statsEnter, [0, 1], [20, 0])}px)`,
        opacity: statsEnter,
      }}>
        {votesCount ? (
          <div style={{
            background: `${primaryColor}f0`, backdropFilter: "blur(20px)",
            borderRadius: 48, paddingTop: 12, paddingBottom: 12, paddingLeft: 20, paddingRight: 24,
            display: "flex", alignItems: "center", gap: 10,
            boxShadow: `0 4px 20px ${primaryColor}99`,
          }}>
            <TrendingUp size={26} color="white" strokeWidth={2} />
            <div style={{ fontFamily: DISPLAY_FONT, fontSize: 34, fontWeight: 900, color: "white", lineHeight: 1 }}>{votesCount.toLocaleString()}</div>
            <div style={{ fontFamily: BODY_FONT, fontSize: 20, color: "rgba(255,255,255,0.88)" }}>upvotes</div>
          </div>
        ) : null}
        {commentsCount ? (
          <div style={{
            background: "rgba(255,255,255,0.18)", backdropFilter: "blur(20px)",
            borderRadius: 48, paddingTop: 12, paddingBottom: 12, paddingLeft: 20, paddingRight: 24,
            display: "flex", alignItems: "center", gap: 10,
            border: "1.5px solid rgba(255,255,255,0.28)",
          }}>
            <Users size={26} color="white" strokeWidth={2} />
            <div style={{ fontFamily: DISPLAY_FONT, fontSize: 34, fontWeight: 900, color: "white", lineHeight: 1 }}>{commentsCount}</div>
            <div style={{ fontFamily: BODY_FONT, fontSize: 20, color: "rgba(255,255,255,0.8)" }}>comments</div>
          </div>
        ) : null}
        {topics && topics.slice(0, 2).map((t, i) => (
          <div key={i} style={{
            background: "rgba(255,255,255,0.14)", backdropFilter: "blur(16px)",
            borderRadius: 48, paddingTop: 12, paddingBottom: 12, paddingLeft: 18, paddingRight: 22,
            border: "1.5px solid rgba(255,255,255,0.22)",
            display: "flex", alignItems: "center", gap: 10,
          }}>
            {topicIcon(t)}
            <div style={{ fontFamily: BODY_FONT, fontSize: 20, color: "rgba(255,255,255,0.9)", fontWeight: 600 }}>{t}</div>
          </div>
        ))}
      </div>

      {/* Dot indicators */}
      {displayImages.length > 1 && (
        <div style={{ position: "absolute", bottom: 330, left: SH, right: SH, display: "flex", justifyContent: "center", gap: 10 }}>
          {displayImages.map((_, i) => (
            <div key={i} style={{
              width: i === currentIdx ? 26 : 9, height: 9, borderRadius: 5,
              background: i === currentIdx ? primaryColor : "rgba(255,255,255,0.35)",
            }} />
          ))}
        </div>
      )}
    </AbsoluteFill>
  );
};

// ── Outro scene — Flaws branding ───────────────────────────────────────────────
const OutroScene: React.FC<{ primaryColor: string; sfxUrl?: string; signoffUrl?: string }> = ({ primaryColor, sfxUrl, signoffUrl }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const bgEnter = spring({ frame, fps, config: { damping: 200 }, durationInFrames: 10 });
  const logoEnter = spring({ frame: frame - 8, fps, config: { damping: 140, stiffness: 80 }, durationInFrames: 20 });
  const textEnter = spring({ frame: frame - 18, fps, config: { damping: 160 }, durationInFrames: 18 });
  const followEnter = spring({ frame: frame - 28, fps, config: { damping: 180 }, durationInFrames: 16 });

  return (
    <AbsoluteFill style={{ backgroundColor: "#080810", justifyContent: "center", alignItems: "center", flexDirection: "column", gap: 32, paddingLeft: SH, paddingRight: SH, paddingTop: SV, paddingBottom: SV }}>
      {/* Sign-off voiceover plays over the outro */}
      {signoffUrl && <Audio src={signoffUrl} volume={1.0} />}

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

      {/* CTA pills */}
      <div style={{
        display: "flex", flexDirection: "column", alignItems: "center", gap: 16,
        transform: makeTransform([translateY(interpolate(followEnter, [0, 1], [24, 0]))]),
        opacity: followEnter,
      }}>
        {/* Like & Comment CTA */}
        <div style={{
          background: "rgba(255,255,255,0.1)",
          border: "1.5px solid rgba(255,255,255,0.25)",
          borderRadius: 100,
          paddingTop: 12, paddingBottom: 12, paddingLeft: 36, paddingRight: 36,
        }}>
          <div style={{ fontFamily: BODY_FONT, fontSize: 30, fontWeight: 600, color: "white", textAlign: "center" }}>
            ❤️ Like if you learned something new
          </div>
        </div>
        {/* Follow CTA — white pill like the others */}
        <div style={{
          background: "rgba(255,255,255,0.1)",
          border: "1.5px solid rgba(255,255,255,0.25)",
          borderRadius: 100,
          paddingTop: 12, paddingBottom: 12, paddingLeft: 36, paddingRight: 36,
        }}>
          <div style={{ fontFamily: BODY_FONT, fontSize: 30, fontWeight: 600, color: "white", textAlign: "center" }}>
            🔔 Follow @ToolsWhisper for daily tools
          </div>
        </div>
        {/* Comment CTA */}
        <div style={{
          background: "rgba(255,255,255,0.1)",
          border: "1.5px solid rgba(255,255,255,0.25)",
          borderRadius: 100,
          paddingTop: 12, paddingBottom: 12, paddingLeft: 36, paddingRight: 36,
        }}>
          <div style={{ fontFamily: BODY_FONT, fontSize: 30, fontWeight: 600, color: "white", textAlign: "center" }}>
            💬 Comment the next tool to review
          </div>
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ── FAAH SFX — plays at specific voiceover moments ─────────────────────────
const FaahSfx: React.FC<{ momentMs: number }> = ({ momentMs }) => {
  const { fps } = useVideoConfig();
  const startFrame = Math.round((momentMs / 1000) * fps);
  return (
    <Sequence from={startFrame} durationInFrames={60}>
      <Audio src="http://localhost:19876/Voicy_FAAH.mp3" volume={0.45} />
    </Sequence>
  );
};

// ── Main composition ──────────────────────────────────────────────────────────
export const VideoComposition: React.FC<VideoProps> = ({
  src, captions, productName, tagline,
  primaryColor, secondaryColor, durationInFrames, scenes, thumbnailUrl, sfxUrl, signoffUrl,
  isProductOfDay, faahMoments,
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
                  isProductOfDay={isProductOfDay}
                />
              </Series.Sequence>
            );
          }

          if (scene.type === "meme_transition") {
            return (
              <Series.Sequence key={scene.id} durationInFrames={dur}>
                <MemeTransition
                  memePath={scene.meme_path ?? undefined}
                  gifUrl={scene.gif_url ?? undefined}
                  clipUrl={scene.clip_url ?? undefined}
                  primaryColor={primaryColor}
                />
              </Series.Sequence>
            );
          }

          if (scene.type === "demo" || scene.type === "demo_2") {
            const demoSrc = scene.type === "demo_2" && scene.clip_url
              ? "http://localhost:19876/" + scene.clip_url
              : src;
            return (
              <Series.Sequence key={scene.id} durationInFrames={dur}>
                <DemoScene src={demoSrc} />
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

          if (scene.type === "ph_media") {
            return (
              <Series.Sequence key={scene.id} durationInFrames={dur}>
                <PHMediaScene
                  mediaType={scene.media_type ?? "images"}
                  mediaUrl={scene.media_url ?? undefined}
                  images={scene.images ?? []}
                  primaryColor={primaryColor}
                  votesCount={scene.votes_count}
                  commentsCount={scene.comments_count}
                  topics={scene.topics ?? []}
                />
              </Series.Sequence>
            );
          }

          if (scene.type === "outro") {
            return (
              <Series.Sequence key={scene.id} durationInFrames={dur}>
                <OutroScene primaryColor={primaryColor} sfxUrl={sfxUrl} signoffUrl={signoffUrl} />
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
      {(faahMoments ?? []).map((ms, i) => (
        <FaahSfx key={i} momentMs={ms} />
      ))}
    </AbsoluteFill>
  );
};
