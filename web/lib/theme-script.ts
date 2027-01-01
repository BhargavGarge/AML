// Shared by the server layout and the client store: no React imports here.
export const THEME_KEY = "aml.theme";

// Runs before the page paints (inlined in layout.tsx), so light mode never flashes dark.
export const THEME_SCRIPT = `try{if(localStorage.getItem("${THEME_KEY}")==="light")document.documentElement.dataset.theme="light"}catch(e){}`;
