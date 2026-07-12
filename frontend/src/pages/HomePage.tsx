import { useRef } from 'react';
import JudiciaryLogo from '../components/home/JudiciaryLogo';
import LandingIcon, { LandingIconName } from '../components/home/LandingIcon';
import LoginCard from '../components/home/LoginCard';

interface TrustItem {
  title: string;
  detail: string;
  icon: LandingIconName;
}

interface JudiciaryFeature {
  title: string;
  detail: string;
  icon: LandingIconName;
}

const trustItems: TrustItem[] = [
  {
    title: 'Protected',
    detail: 'Enterprise security',
    icon: 'shield',
  },
  {
    title: 'Trusted',
    detail: 'Official court records',
    icon: 'audit',
  },
];

const judiciaryFeatures: JudiciaryFeature[] = [
  {
    title: 'Secure by Design',
    detail: 'Data encryption, access control and audit logging.',
    icon: 'shield',
  },
  {
    title: 'Easy Discovery',
    detail: 'Find files quickly with OCR and advanced search.',
    icon: 'search',
  },
  {
    title: 'Reliable Archive',
    detail: 'Preserve records with backups and retention controls.',
    icon: 'cloud',
  },
];

export default function HomePage() {
  const loginRef = useRef<HTMLElement | null>(null);

  const focusLogin = () => {
    loginRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    window.setTimeout(() => {
      loginRef.current?.querySelector<HTMLInputElement>('input[name="email"]')?.focus();
    }, 250);
  };

  return (
    <div className="dv-home dv-mock-home">
      <section className="dv-mock-hero-shell" id="home">
        <header className="dv-mock-navbar">
          <a className="dv-mock-brand" href="#home" aria-label="DocuVault home">
            <JudiciaryLogo className="dv-mock-brand-logo" />
            <span className="dv-mock-brand-rule" aria-hidden="true" />
            <span>
              <strong>DocuVault</strong>
              <small>Judiciary of Eswatini</small>
            </span>
          </a>

          <nav className="dv-mock-nav-links" aria-label="Primary navigation">
            <a href="#features">Features</a>
            <a href="#security">Security</a>
            <a href="#support">Support</a>
          </nav>

          <button className="dv-mock-signin" type="button" onClick={focusLogin}>
            <LandingIcon name="lock" size={21} />
            Sign In
          </button>
        </header>

        <main className="dv-mock-hero">
          <div className="dv-mock-copy">
            <h1>
              Secure Court{' '}
              <br />
              Archive
            </h1>
            <span className="dv-mock-gold-rule" aria-hidden="true" />
            <p>Access trusted records in one protected workspace.</p>

            <div className="dv-mock-trust-list" aria-label="DocuVault trust assurances">
              {trustItems.map((item) => (
                <article key={item.title}>
                  <span className="dv-mock-trust-icon">
                    <LandingIcon name={item.icon} size={31} />
                  </span>
                  <span>
                    <strong>{item.title}</strong>
                    <small>{item.detail}</small>
                  </span>
                </article>
              ))}
            </div>
          </div>

          <img
            className="dv-mock-archive-art"
            src="/docuvault-archive-hero.png"
            alt=""
            aria-hidden="true"
            loading="eager"
            decoding="async"
          />

          <LoginCard cardRef={loginRef} />
        </main>
      </section>

      <section className="dv-judiciary-section" id="features">
        <div className="dv-judiciary-heading">
          <span aria-hidden="true" />
          <h2>Built for the Judiciary</h2>
          <span aria-hidden="true" />
        </div>

        <div className="dv-judiciary-features" id="security">
          {judiciaryFeatures.map((feature) => (
            <article key={feature.title}>
              <span className="dv-judiciary-icon">
                <LandingIcon name={feature.icon} size={44} />
              </span>
              <span>
                <h3>{feature.title}</h3>
                <p>{feature.detail}</p>
              </span>
            </article>
          ))}
        </div>
      </section>

      <footer className="dv-mock-footer" id="support">
        <span>Judiciary of Eswatini</span>
        <a href="mailto:info@judiciary.org.sz">info@judiciary.org.sz</a>
      </footer>
    </div>
  );
}
