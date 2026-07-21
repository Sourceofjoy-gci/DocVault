import LandingIcon from './LandingIcon';

export default function Footer() {
  return (
    <footer className="dv-footer" id="about">
      <div className="dv-footer-main">
        <div className="dv-footer-brand">
          <span className="dv-brand-mark" aria-hidden="true">
            <svg viewBox="0 0 32 32" fill="none">
              <path d="M7 8.5 16 4l9 4.5v7.4C25 23.1 16 28 16 28S7 23.1 7 15.9V8.5Z" />
              <path d="M11 21.5h10M12.5 18.5h7M12 12.5h8l-4-2.5-4 2.5Z" />
              <path d="M13 12.5v6M16 12.5v6M19 12.5v6" />
            </svg>
          </span>
          <div>
            <strong>DocuVault</strong>
            <span>Master of the High Court Digital Archive</span>
          </div>
          <p>Secure. Compliant. Reliable.</p>
        </div>

        <nav className="dv-footer-column" aria-label="Quick links">
          <strong>Quick Links</strong>
          <a href="#home">Home</a>
          <a href="#features">Features</a>
          <a href="#security">Security</a>
          <a href="#about">About</a>
        </nav>

        <nav className="dv-footer-column" aria-label="Resources">
          <strong>Resources</strong>
          <a href="#features">User Guide</a>
          <a href="#features">FAQs</a>
          <a href="#features">System Requirements</a>
          <a href="mailto:info@judiciary.org.sz">Support</a>
        </nav>

        <nav className="dv-footer-column" aria-label="Legal">
          <strong>Legal</strong>
          <a href="#security">Privacy Policy</a>
          <a href="#security">Terms of Use</a>
          <a href="#security">Data Protection</a>
          <a href="#security">Retention Policy</a>
        </nav>

        <address className="dv-footer-column dv-contact-column">
          <strong>Contact Us</strong>
          <span>
            <LandingIcon name="mail" size={16} />
            info@judiciary.org.sz
          </span>
          <span>
            <LandingIcon name="phone" size={16} />
            +268 2404 2081
          </span>
          <span>
            <LandingIcon name="pin" size={16} />
            Master of the High Court Office
          </span>
        </address>
      </div>

      <div className="dv-footer-bottom">
        <span>© 2026 Judiciary of Eswatini. All rights reserved.</span>
        <span>
          <LandingIcon name="lock" size={14} />
          Secure Digital Archive for a Trusted Institution
        </span>
      </div>
    </footer>
  );
}
