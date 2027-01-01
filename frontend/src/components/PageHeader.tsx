import "./PageHeader.css";

interface PageHeaderProps {
  title: string;
}

export default function PageHeader({ title }: PageHeaderProps) {
  return (
    <header className="page-header" role="banner">
      <h1>{title}</h1>
    </header>
  );
}
