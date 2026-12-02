import { Component, type ReactNode } from "react";

/** Keeps the rest of the app alive when one screen throws: shows the error instead of a black page. */
export class ErrorBoundary extends Component<{ children: ReactNode; name?: string }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  render() {
    if (this.state.error) {
      return (
        <div className="panel" style={{ padding: 16 }}>
          <div className="summary bad" style={{ display: "block" }}>
            <b>Ovaj ekran se nije mogao prikazati{this.props.name ? ` (${this.props.name})` : ""}.</b> Ostatak aplikacije radi.
            <div className="mono small" style={{ marginTop: 6 }}>{this.state.error.message}</div>
          </div>
          <div className="row" style={{ marginTop: 10, gap: 8 }}>
            <button className="btn" onClick={() => this.setState({ error: null })}>Pokušaj ponovno</button>
            <span className="dim small">Pošalji ovu poruku Claudeu ako se ponavlja.</span>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
