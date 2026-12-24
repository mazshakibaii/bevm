import { Link } from '@tanstack/react-router';
import ruby from '@/assets/ruby.png';

export function Hero() {
  return (
    <header className="ao-hero not-prose">
      <div className="ao-hero-art" aria-hidden="true">
        <img src={ruby} alt="" width="339" height="560" decoding="async" />
      </div>
      <p className="ao-kicker">Developer documentation</p>
      <h1>
        An Ethereum Virtual Machine
        <br />
        <span>written in Blood.</span>
      </h1>
      <p className="ao-lede">
        BEVM is an MIT-licensed Osaka execution prototype. Run a transaction against a starting state, inspect the
        changes, or step through bytecode one instruction at a time.
      </p>
      <div className="ao-actions">
        <Link to="/$slug" params={{ slug: 'quickstart' }} className="ao-button">
          Quickstart
        </Link>
        <Link to="/$slug" params={{ slug: 'api' }} className="ao-button ao-button-quiet">
          API reference
        </Link>
      </div>
    </header>
  );
}
