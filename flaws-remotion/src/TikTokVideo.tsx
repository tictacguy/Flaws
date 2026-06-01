import { Caption, createTikTokStyleCaptions } from "@remotion/captions";
import { fitText } from "@remotion/layout-utils";
import { makeTransform, scale, translateY } from "@remotion/animation-utils";
import {
  AbsoluteFill,
  CalculateMetadataFunction,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { z } from "zod";

const FONT_FAMILY = "TheBoldFont";
const SWITCH_EVERY_MS = 1400;

export const schema = z.object({
  src: z.string(),
  captions: z.array(z.object({
    text: z.string(),
    startMs: z.number(),
    endMs: z.number(),
    timestampMs: z.number(),
    confidence: z.number(),
  })),
  productName: z.string(),
  tagline: z.string(),
  accentColor: z.string().default("#FFE500"),
  durationInFrames: z.number(),
});

export type VideoProps = z.infer<typeof schema>;

export const calculateMetadata: CalculateMetadataFunction<VideoProps> = async ({ props }) => {
  return { fps: 30, durationInFrames: props.durationInFrames };
};

// Subtitle box at bottom — colored border, semi-transparent bg
const SubtitleBox: React.FC<{
  page: ReturnType<typeof createTikTokStyleCaptions>["pages"][0];
  accentColor: string;
}> = ({ page, accentColor }) => {
  const frame = useCurrentFrame();
  const { fps, width } = useVideoConfig();
  const timeInMs = (frame / fps) * 1000;

  const enter = spring({ frame, fps, config: { damping: 300 }, durationInFrames: 4 });

  const fitted = fitText({
    fontFamily: FONT_FAMILY,
    text: page.text,
    withinWidth: width * 0.82,
    textTransform: "uppercase",
  });
  const fontSize = Math.min(88, fitted.fontSize);

  return (
    <AbsoluteFill
      style={{
        justifyContent: "flex-end",
        alignItems: "center",
        paddingBottom: 120,
      }}
    >
      <div
        style={{
          background: "rgba(0,0,0,0.72)",
          borderRadius: 18,
          borderLeft: `6px solid ${accentColor}`,
          padding: "18px 28px",
          maxWidth: "86%",
          transform: makeTransform([
            scale(interpolate(enter, [0, 1], [0.94, 1])),
            translateY(interpolate(enter, [0, 1], [20, 0])),
          ]),
          opacity: enter,
        }}
      >
        <div
          style={{
            fontFamily: FONT_FAMILY,
            fontSize,
            textTransform: "uppercase",
            lineHeight: 1.15,
            textAlign: "center",
          }}
        >
          {page.tokens.map((t) => {
            const relStart = t.fromMs - page.startMs;
            const relEnd = t.toMs - page.startMs;
            const active = relStart <= timeInMs && relEnd > timeInMs;
            return (
              <span
                key={t.fromMs}
                style={{
                  color: active ? accentColor : "white",
                  whiteSpace: "pre",
                  WebkitTextStroke: active ? "0px" : "0px",
                  transition: "color 0.05s",
                }}
              >
                {t.text}
              </span>
            );
          })}
        </div>
      </div>
    </AbsoluteFill>
  );
};

// Top badge — product name + tagline
const ProductBadge: React.FC<{ name: string; tagline: string; accentColor: string }> = ({
  name, tagline, accentColor,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 200 }, durationInFrames: 18 });

  return (
    <AbsoluteFill
      style={{ justifyContent: "flex-start", alignItems: "center", paddingTop: 72 }}
    >
      <div
        style={{
          background: "rgba(0,0,0,0.60)",
          borderRadius: 16,
          borderBottom: `4px solid ${accentColor}`,
          padding: "14px 26px",
          maxWidth: "80%",
          textAlign: "center",
          transform: makeTransform([translateY(interpolate(enter, [0, 1], [-50, 0]))]),
          opacity: enter,
        }}
      >
        <div style={{ color: accentColor, fontFamily: FONT_FAMILY, fontSize: 52, textTransform: "uppercase", letterSpacing: 2 }}>
          {name}
        </div>
        <div style={{ color: "rgba(255,255,255,0.85)", fontFamily: "sans-serif", fontSize: 26, marginTop: 6 }}>
          {tagline}
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const TikTokVideo: React.FC<VideoProps> = ({
  src, captions, productName, tagline, accentColor, durationInFrames,
}) => {
  const { fps } = useVideoConfig();

  const { pages } = createTikTokStyleCaptions({
    combineTokensWithinMilliseconds: SWITCH_EVERY_MS,
    captions,
  });

  return (
    <AbsoluteFill style={{ backgroundColor: "black" }}>
      {/* Full-screen video background */}
      <AbsoluteFill>
        <OffthreadVideo
          style={{ objectFit: "cover", width: "100%", height: "100%" }}
          src={src}
        />
      </AbsoluteFill>

      {/* Gradient overlay — top and bottom for readability */}
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(to bottom, rgba(0,0,0,0.55) 0%, transparent 25%, transparent 60%, rgba(0,0,0,0.75) 100%)",
          pointerEvents: "none",
        }}
      />

      {/* Product badge top */}
      <ProductBadge name={productName} tagline={tagline} accentColor={accentColor} />

      {/* Subtitle pages */}
      {pages.map((page, i) => {
        const next = pages[i + 1] ?? null;
        const from = Math.round((page.startMs / 1000) * fps);
        const endFrame = next
          ? Math.round((next.startMs / 1000) * fps)
          : durationInFrames;
        const dur = Math.min(endFrame - from, Math.round((SWITCH_EVERY_MS / 1000) * fps) + 10);
        if (dur <= 0) return null;
        return (
          <Sequence key={i} from={from} durationInFrames={dur}>
            <SubtitleBox page={page} accentColor={accentColor} />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
