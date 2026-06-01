import re
import json
from bedrock import invoke_coding

_REFERENCE = r"""
=== REMOTION INFOGRAPHIC REFERENCE ===

You generate ONLY FeatureInfographic — a stunning animated infographic card.
The rest of the video is handled separately. Make this VISUALLY IMPRESSIVE.

Imports (use exactly):
  import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig, Easing } from "remotion";
  import { makeTransform, scale as scaleTransform, translateY, rotate } from "@remotion/animation-utils";
  import { loadFont as loadOutfit } from "@remotion/google-fonts/Outfit";
  import { loadFont as loadPoppins } from "@remotion/google-fonts/Poppins";
  import { Search, Zap, Shield, Brain, Video, Mic, FileText, Globe, Lock, Cpu, Star, CheckCircle, Sparkles, Clock, Database, Eye, Download, Layers, Wand2 } from "lucide-react";
  const { fontFamily: DISPLAY_FONT } = loadOutfit();
  const { fontFamily: BODY_FONT } = loadPoppins();

Props (MUST match exactly):
  export type FeatureProps = {
    textOverlay: string; caption: string;
    primaryColor: string; secondaryColor: string;
    icon: string | null; index: number;
  };
  export const FeatureInfographic: React.FC<FeatureProps> = ({ textOverlay, caption, primaryColor, secondaryColor, icon, index }) => { ... };

THREE DISTINCT LAYOUTS — pick based on index % 3:

LAYOUT 0 — "STAT CARD":
  Background: #080810 + radial glow top-left + 10 animated particles
  Card (centered, 86% wide, glassmorphism):
    - Animated accent line (0→240px, Easing.out cubic)
    - Icon box (72x72) + headline row
    - Animated divider line
    - 2-3 bullet points sliding in from left (staggered)
    - Large animated % counter at bottom with gradient progress bar

LAYOUT 1 — "BEFORE/AFTER COMPARISON" (VERTICAL — portrait TikTok, NO side-by-side):
  Background: #080810 + radial glow center + particles
  Top: large headline centered (min 72px), spring entrance
  Middle-top: "BEFORE" full-width box (red tint, slides from top, icon + text min 40px)
  Faded "VS" text between boxes (large, decorative)
  Middle-bottom: "AFTER" full-width box (green tint, slides from bottom, checkmark + text min 40px)
  Stack vertically — each box takes full card width

LAYOUT 2 — "STEP FLOW":
  Background: #080810 + radial glow bottom-right + particles
  Top: icon + headline
  Middle: 3 vertical steps with connecting animated line
    Each step: numbered circle (primaryColor) + step text
    Line draws downward as steps appear (height 0→full, staggered)
  Bottom: result badge (primaryColor bg, white text, rounded pill)
  Decorative: large faded step number

ANIMATION RULES (all elements must animate):
  - Spring entrances: spring({ frame: frame - delay, fps, config: { damping: 140, stiffness: 90 }, durationInFrames: 22 })
  - Stagger: each element 8-10 frames after previous
  - Particles: y = ((frame * speed + i*30) % 115) - 8, opacity oscillates with Math.sin
  - Counter: interpolate(frame, [20, 55], [0, 95], { extrapolateRight: "clamp", easing: Easing.out(Easing.quad) })
  - Line draw: interpolate(frame, [30, 55], [0, fullHeight], { extrapolateRight: "clamp" })
  - NO textShadow, NO WebkitTextStroke

CRITICAL:
  - ALL hooks at TOP LEVEL of FeatureInfographic — never inside map/conditions
  - Do NOT import @remotion/transitions, @remotion/shapes, @remotion/text
  - ALWAYS alias: import { makeTransform, scale as scaleTransform, translateY } from "@remotion/animation-utils"
  - Card CENTERED: AbsoluteFill justifyContent:"center" alignItems:"center"
  - VERTICAL LAYOUT: 1080x1920 portrait TikTok. Stack elements TOP-TO-BOTTOM only. NO side-by-side columns — they are too narrow to read on mobile.
  - TEXT SIZES: headline min 72px, body text min 40px, labels/tags min 28px. If it looks small on desktop it is UNREADABLE on mobile.
  - Card width 86%, content stacks vertically inside with generous padding.
  - Before/After layout: stack vertically (Before on top, After below), NOT side by side.
  - Step flow: each step full width, stacked vertically.
=== END REFERENCE ===
"""

_CODEGEN = """
Generate FeatureInfographic for this product. Make it STUNNING and VARIED.

Product: {name}
Primary color: {primary}
Secondary color: {secondary}

Feature scenes:
{scenes_json}

IMPORTANT:
- Each feature scene uses a DIFFERENT layout (index 0=stat, 1=comparison, 2=flow)
- Use the actual feature content (textOverlay, caption, icon) from each scene
- Colors: use primaryColor and secondaryColor throughout, vary opacity
- The component receives index as prop — use it to select layout

Generate ONLY the complete FeatureInfographic.tsx file starting with imports.
Export FeatureProps type and FeatureInfographic component. No markdown.
"""

_FIX = """
This FeatureInfographic has a runtime error. Fix it.

ERROR: {error}

COMPONENT:
{code}

Return ONLY the complete corrected TSX file. No explanation.
"""


def generate_feature_infographic(composition: dict, product: dict) -> str:
    feature_scenes = [s for s in composition.get("scenes", []) if s.get("type") == "feature"]
    brand = composition.get("brand", {})

    print("   \U0001f4bb  Coding model generating FeatureInfographic...")

    prompt = (
        _REFERENCE
        + _CODEGEN.format(
            name=product["name"],
            primary=brand.get("primary_color", "#6366F1"),
            secondary=brand.get("secondary_color", "#A855F7"),
            scenes_json=json.dumps(feature_scenes, indent=2),
        )
    )

    code = _extract_code(invoke_coding(prompt, max_tokens=10000))
    return _hard_patch(code)


def fix_infographic(code: str, error: str, attempt: int) -> str:
    # Hard-patch known errors before asking the model
    if 'transforms.join is not a function' in error or 'join is not a function' in error:
        # makeTransform must receive an array
        code = re.sub(r'makeTransform\(([^\[\(][^)]+)\)', r'makeTransform([\1])', code)
        code = _hard_patch(code)
        return code
    prefix = _REFERENCE if attempt >= 2 else ""
    prompt = prefix + _FIX.format(error=error[:500], code=code[:9000])
    fixed = _extract_code(invoke_coding(prompt, max_tokens=10000))
    return _hard_patch(fixed) if len(fixed) > 200 else code


def _hard_patch(code: str) -> str:
    code = re.sub(r'import[^;]+from "@remotion/transitions[^"]*";\n?', '', code)
    code = re.sub(r'import[^;]+from "@remotion/shapes[^"]*";\n?', '', code)
    code = code.replace('@remotion/text"', '@remotion/layout-utils"')
    code = re.sub(
        r'import\s*\{[^}]*\}\s*from\s*"@remotion/animation-utils"',
        'import { makeTransform, scale as scaleTransform, translateY, rotate } from "@remotion/animation-utils"',
        code,
    )
    if '@remotion/animation-utils' not in code and any(fn in code for fn in ['makeTransform', 'translateY']):
        code = 'import { makeTransform, scale as scaleTransform, translateY, rotate } from "@remotion/animation-utils";\n' + code
    # Fix makeTransform called without array brackets
    code = re.sub(r'makeTransform\(([^\[\]][^)]+)\)', r'makeTransform([\1])', code)
    # Replace scale( only inside makeTransform([...]) calls, not in CSS strings
    code = re.sub(r'(makeTransform\(\[.*?)(?<![a-zA-Z])scale\(', r'\1scaleTransform(', code)
    # Also fix standalone makeTransform calls with scale
    code = re.sub(r'(?<=\[)\s*scale\(', ' scaleTransform(', code)
    if 'LucideIcons.' in code:
        code = re.sub(r'import \* as LucideIcons from "lucide-react";\n?', '', code)
        if 'lucide-react' not in code:
            code = 'import { Search, Zap, Shield, Brain, Video, Mic, FileText, Globe, Lock, Cpu, Star, CheckCircle, Sparkles, Clock, Database, Eye, Download, Layers, Wand2 } from "lucide-react";\n' + code
        code = re.sub(r'LucideIcons\.([A-Z][a-zA-Z]+)', r'\1', code)
    return code


def _extract_code(raw: str) -> str:
    if "</reasoning>" in raw:
        raw = raw[raw.index("</reasoning>") + len("</reasoning>"):].strip()
    fence_match = re.search(r"```(?:tsx?|typescript|javascript)?\s*\n([\s\S]+?)\n```", raw)
    if fence_match:
        raw = fence_match.group(1)
    else:
        raw = re.sub(r"^```(?:tsx?|typescript|javascript)?\s*\n?", "", raw, flags=re.MULTILINE)
        raw = re.sub(r"\n?```\s*$", "", raw, flags=re.MULTILINE)
    for marker in ["import ", "import{"]:
        idx = raw.find(marker)
        if idx >= 0:
            return raw[idx:].strip()
    return raw.strip()
