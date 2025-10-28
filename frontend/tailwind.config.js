/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html","./src/**/*.{ts,tsx,js,jsx}"],
  theme: {
    extend: {
      colors: { brand: "#8CAB85" },
      letterSpacing: { "12p5": "0.125em", "3p": "0.03em" },
      lineHeight: { "146p5": "1.465", "130p5": "1.305" },
      maxWidth: { "hero-img": "600px" },
    },
    fontFamily: {
      mont: ["Montserrat","system-ui","-apple-system","sans-serif"],
    },
  },
  plugins: [],
}
 