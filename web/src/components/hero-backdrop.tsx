// Fondo "ambiental" de los paneles protagonistas (Obsesión, nº 1 de Tops):
// la propia portada, muy desenfocada (blur 60 px; 40 px en móvil), con una
// capa encima (--heroe-capa) que garantiza el contraste del texto.
// El panel que lo usa debe ser "relative overflow-hidden" y poner su
// contenido en "relative" para quedar por encima.

export function HeroBackdrop({ src }: { src: string | null }) {
  return (
    <>
      {src && (
        <img
          src={src}
          alt=""
          aria-hidden="true"
          className="absolute -left-[20%] -top-[40%] h-[180%] w-[140%] max-w-none object-cover opacity-85 blur-[40px] saturate-[1.2] md:-left-[10%] md:-top-[30%] md:h-[160%] md:w-[120%] md:blur-[60px]"
        />
      )}
      <div aria-hidden="true" className="absolute inset-0 bg-heroe-capa" />
    </>
  );
}
