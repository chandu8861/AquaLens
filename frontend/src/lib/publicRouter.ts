function scrollToHash(hash: string) {
  const id = hash.replace(/^#/, "");
  let attempts = 0;
  const tryScroll = () => {
    const el = document.getElementById(id);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "start" });
    } else if (attempts < 10) {
      attempts += 1;
      window.setTimeout(tryScroll, 100);
    }
  };
  tryScroll();
}

export function navigatePublic(path: string) {
  const [pathname, hash] = path.split("#");
  const targetPath = pathname || window.location.pathname;
  if (targetPath !== window.location.pathname) {
    window.history.pushState({}, "", targetPath);
    window.dispatchEvent(new PopStateEvent("popstate"));
    window.scrollTo({ top: 0 });
  }
  if (hash) {
    window.history.pushState({}, "", `${targetPath}#${hash}`);
    scrollToHash(hash);
  } else if (targetPath !== window.location.pathname) {
    window.scrollTo({ top: 0 });
  }
}
