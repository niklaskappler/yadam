import { SoundPage } from "../../sound-page";

export default async function Page({ params }: PageProps<"/sounds/[asset]">) {
  const { asset } = await params;
  return <SoundPage key={asset} id={decodeURIComponent(asset)} />;
}
