import Image from "next/image";

export function BrandMark() {
  return (
    <Image
      src="/brand/logo.png"
      alt=""
      className="brand__mark"
      width={32}
      height={32}
      aria-hidden="true"
    />
  );
}

export function Brand() {
  return (
    <span className="brand">
      <BrandMark />
      <span className="brand__word">Baka-chan</span>
    </span>
  );
}