import scrape from "website-scraper";

const [mode, url, directory] = process.argv.slice(2);
const plugins = [];
if (mode === "puppeteer") {
  const {default: PuppeteerPlugin} = await import("website-scraper-puppeteer");
  plugins.push(new PuppeteerPlugin({
    launchOptions: {
      executablePath: process.env.CHROME,
      headless: true,
      defaultViewport: {width: 1440, height: 900, deviceScaleFactor: 1},
    },
    gotoOptions: { waitUntil: "networkidle0" },
  }));
}
await scrape({urls: [{url, filename: "index.html"}], directory, plugins, recursive: false});
