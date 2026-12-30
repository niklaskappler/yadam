import { FamilyPage } from "../../family-page";

export default async function FontFamilyRoute({ params, searchParams }: PageProps<"/fonts/[family]">) {
  const { family } = await params;
  const { style } = await searchParams;
  return <FamilyPage familyKey={family} initialStyle={typeof style === "string" ? style : ""} />;
}
