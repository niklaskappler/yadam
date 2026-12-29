import PresetWorkspace from "../../preset-workspace";

export default async function PresetPage({ params }) {
  const { asset } = await params;
  return <PresetWorkspace id={asset} />;
}
