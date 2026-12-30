import PresetWorkspace from "../../preset-workspace";

export default async function PresetPage({ params }: PageProps<"/presets/[asset]">) {
  const { asset } = await params;
  return <PresetWorkspace key={asset} id={asset} />;
}
