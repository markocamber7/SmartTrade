import { Card, Disclaimer, TopBar } from "../components/ui";

export default function InstrumentDetail() {
  return (
    <>
      <TopBar title="Detalji" />
      <Card>
        <div className="nodata">Uskoro.</div>
      </Card>
      <Disclaimer />
    </>
  );
}
