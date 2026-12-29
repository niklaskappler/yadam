import { FamilyPage } from "../../library";

export default async function FontFamilyRoute({ params, searchParams }) {
  const { family } = await params;
  const { style } = await searchParams;
  return <FamilyPage familyKey={family} initialStyle={typeof style === "string" ? style : ""} />;
}
