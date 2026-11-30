import { Card, Disclaimer, TopBar } from "../components/ui";

export default function Notifications() {
  return (
    <>
      <TopBar title="Obavijesti" />
      <Card>
        <div className="nodata">Uskoro.</div>
      </Card>
      <Disclaimer />
    </>
  );
}
