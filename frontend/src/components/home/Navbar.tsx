import LandingIcon from './LandingIcon';

interface NavbarProps {
  onSignIn: () => void;
}

export default function Navbar({ onSignIn }: NavbarProps) {
  return (
    <header className="dv-navbar">
      <a className="dv-brand" href="#home" aria-label="DocuVault home">
        <span className="dv-brand-mark" aria-hidden="true">
          <svg viewBox="0 0 32 32" fill="none">
            <path d="M7 8.5 16 4l9 4.5v7.4C25 23.1 16 28 16 28S7 23.1 7 15.9V8.5Z" />
            <path d="M11 21.5h10M12.5 18.5h7M12 12.5h8l-4-2.5-4 2.5Z" />
            <path d="M13 12.5v6M16 12.5v6M19 12.5v6" />
          </svg>
        </span>
        <span>
          <strong>DocuVault</strong>
          <small>Master of the High Court Digital Archive</small>
        </span>
      </a>
      <nav className="dv-nav-links" aria-label="Primary">
        <a href="#home">Home</a>
        <a href="#features">Features</a>
        <a href="#security">Security</a>
        <a href="#about">About</a>
      </nav>
      <button className="dv-nav-signin" type="button" onClick={onSignIn}>
        <LandingIcon name="lock" size={16} />
        Sign In
      </button>
    </header>
  );
}
