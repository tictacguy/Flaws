import { Composition } from "remotion";
import { VideoComposition, videoSchema, calculateMetadata } from "./VideoComposition";

export const RemotionRoot: React.FC = () => (
  <Composition
    id="VideoComposition"
    component={VideoComposition}
    calculateMetadata={calculateMetadata}
    schema={videoSchema}
    width={1080}
    height={1920}
    defaultProps={{
      src: "",
      captions: [],
      productName: "Product",
      tagline: "Tagline",
      primaryColor: "#6366F1",
      secondaryColor: "#A855F7",
      durationInFrames: 900,
      scenes: [],
      thumbnailUrl: "",
      sfxUrl: "",
      signoffUrl: "",
      isProductOfDay: false,
      faahMoments: [],
    }}
  />
);
