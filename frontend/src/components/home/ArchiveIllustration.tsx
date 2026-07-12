import LandingIcon from './LandingIcon';

const documents = [
  { title: 'Estate File', detail: 'PDF - 2.4 MB', tag: 'Estate' },
  { title: 'Trust Deed', detail: 'PDF - 1.8 MB', tag: 'Trust' },
  { title: 'Insolvency Report', detail: 'PDF - 3.2 MB', tag: 'Insolvency' },
];

const metadata = [
  ['Case Type', 'Estate'],
  ['Year', '2024'],
  ['Matter No.', 'HC/2024/2024'],
  ['Document Type', 'Report'],
  ['Status', 'Active'],
];

export default function ArchiveIllustration() {
  return (
    <div className="dv-archive-visual" aria-label="DocuVault repository preview">
      <div className="dv-search-chip">
        <LandingIcon name="search" size={16} />
        <span>Search documents, cases, metadata...</span>
        <LandingIcon name="close" size={14} />
      </div>

      <div className="dv-conversion-scene">
        <div className="dv-physical-archive" aria-hidden="true">
          <span className="dv-paper dv-paper-one" />
          <span className="dv-paper dv-paper-two" />
          <span className="dv-paper dv-paper-three" />
          <span className="dv-manila-folder dv-folder-one" />
          <span className="dv-manila-folder dv-folder-two" />
          <span className="dv-manila-folder dv-folder-three" />
        </div>

        <span className="dv-conversion-arrow" aria-hidden="true" />

        <div className="dv-digital-archive">
          <div className="dv-file-stack">
            {documents.map((document) => (
              <article className="dv-file-card" key={document.title}>
                <span className="dv-file-type">
                  <LandingIcon name="file" size={18} />
                </span>
                <span>
                  <strong>{document.title}</strong>
                  <small>{document.detail}</small>
                </span>
                <em>{document.tag}</em>
              </article>
            ))}
          </div>

          <div className="dv-blue-folder" aria-hidden="true">
            <span className="dv-folder-tab" />
            <span className="dv-folder-lock">
              <LandingIcon name="lock" size={30} />
            </span>
          </div>

          <aside className="dv-metadata-panel">
            <h3>Metadata</h3>
            <dl>
              {metadata.map(([label, value]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{value}</dd>
                </div>
              ))}
            </dl>
            <span className="dv-verified">
              <LandingIcon name="shield" size={14} />
              Verified
            </span>
          </aside>

          <div className="dv-hologram-base" aria-hidden="true">
            <span className="dv-ring dv-ring-one" />
            <span className="dv-ring dv-ring-two" />
            <span className="dv-core-light" />
            <div className="dv-orbit-icons">
              <span>
                <LandingIcon name="cloud" size={23} />
              </span>
              <span>
                <LandingIcon name="shield" size={23} />
              </span>
              <span>
                <LandingIcon name="audit" size={23} />
              </span>
              <span>
                <LandingIcon name="folder" size={23} />
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
