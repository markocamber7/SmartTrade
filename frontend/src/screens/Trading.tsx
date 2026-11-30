import { Card, Disclaimer, TopBar } from "../components/ui";

export default function Trading() {
  return (
    <>
      <TopBar title="Trading" />
      <Card>
        <div className="nodata">Uskoro.</div>
      </Card>
      <Disclaimer />
    </>
  );
}
