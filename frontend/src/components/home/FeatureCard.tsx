import LandingIcon, { LandingIconName } from './LandingIcon';

interface FeatureCardProps {
  title: string;
  description: string;
  icon: LandingIconName;
  index: number;
}

export default function FeatureCard({ title, description, icon, index }: FeatureCardProps) {
  return (
    <article className="dv-feature-card" style={{ animationDelay: `${index * 70}ms` }}>
      <span className="dv-feature-icon">
        <LandingIcon name={icon} />
      </span>
      <h3>{title}</h3>
      <p>{description}</p>
    </article>
  );
}
