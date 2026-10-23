// Tema elegido a mano (menú de cuenta): se guarda en el navegador y se
// aplica ANTES de pintar la página, con un script mínimo en <head>. Sin él,
// la página saldría un instante con el tema del sistema y luego cambiaría.
//
// Valores: "system" (sigue al sistema, por defecto), "dark" o "light".

export const THEME_KEY = "sona-tema";

const code = `try{var t=localStorage.getItem("${THEME_KEY}");if(t==="dark"||t==="light")document.documentElement.dataset.theme=t}catch(e){}`;

export function ThemeScript() {
  return <script dangerouslySetInnerHTML={{ __html: code }} />;
}
