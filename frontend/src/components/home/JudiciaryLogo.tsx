interface JudiciaryLogoProps {
  className?: string;
}

export default function JudiciaryLogo({ className = '' }: JudiciaryLogoProps) {
  return (
    <img
      className={className}
      src="/judiciary-eswatini-logo.jpeg"
      alt="The Judiciary of Eswatini"
      loading="eager"
      decoding="async"
    />
  );
}
