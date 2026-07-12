import LandingIcon, { LandingIconName } from './LandingIcon';

interface SecurityFeatureProps {
  title: string;
  detail: string;
  icon: LandingIconName;
}

export default function SecurityFeature({ title, detail, icon }: SecurityFeatureProps) {
  return (
    <article className="dv-security-feature">
      <span className="dv-security-icon">
        <LandingIcon name={icon} size={20} />
      </span>
      <span>
        <strong>{title}</strong>
        <small>{detail}</small>
      </span>
    </article>
  );
}
