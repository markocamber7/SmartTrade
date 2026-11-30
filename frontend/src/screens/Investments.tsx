import { Card, Disclaimer, TopBar } from "../components/ui";

export default function Investments() {
  return (
    <>
      <TopBar title="Ulaganja" />
      <Card>
        <div className="nodata">Uskoro.</div>
      </Card>
      <Disclaimer />
    </>
  );
}
