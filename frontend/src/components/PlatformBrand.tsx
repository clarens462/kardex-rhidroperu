import './PlatformBrand.css';

/** Platform identity only. Customer branding must come from an authorized contract. */
export function PlatformBrand() {
  return <span className="kardex-platform">
    <span className="kardex-platform-mark" aria-hidden="true">K</span>
    <span className="kardex-platform-name">Kardex <b>ERP</b></span>
  </span>;
}
