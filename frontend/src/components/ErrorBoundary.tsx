import { Component, type ReactNode } from "react";

/** Keeps the rest of the app alive when one screen throws: shows the error instead of a black page. */
export class ErrorBoundary extends Component<{ children: ReactNode; name?: string; autoRetry?: boolean }, { error: Error | null; tries: number }> {
  state = { error: null as Error | null, tries: 0 };
  private timer: ReturnType<typeof setTimeout> | null = null;

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch() {
    // a chart can hit a bad candle or a short outage: start it again by itself a few times before showing the error
    if (this.props.autoRetry && this.state.tries < 3) {
      this.timer = setTimeout(() => this.setState((s) => ({ error: null, tries: s.tries + 1 })), 1500);
    }
  }

  componentWillUnmount() {
    if (this.timer) clearTimeout(this.timer);
  }

  render() {
    if (this.state.error) {
      if (this.props.autoRetry && this.state.tries < 3) return <div className="nodata">Ponovno pokrećem {this.props.name ?? "ekran"}…</div>;
      return (
        <div className="panel" style={{ padding: 16 }}>
          <div className="summary bad" style={{ display: "block" }}>
            <b>Ovaj ekran se nije mogao prikazati{this.props.name ? ` (${this.props.name})` : ""}.</b> Ostatak aplikacije radi.
            <div className="mono small" style={{ marginTop: 6 }}>{this.state.error.message}</div>
          </div>
          <div className="row" style={{ marginTop: 10, gap: 8 }}>
            <button className="btn" onClick={() => this.setState({ error: null, tries: 0 })}>Pokušaj ponovno</button>
            <span className="dim small">Pošalji ovu poruku Claudeu ako se ponavlja.</span>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
