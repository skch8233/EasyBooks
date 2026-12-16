import { useEffect, useState } from "react";
import axios from "axios";
import { Download } from "lucide-react";

// Round 45: direct download of the latest offline Windows installer (same source as the /download page)
let cached = null;
export const useOfflineUrl = () => {
  const [url, setUrl] = useState(cached);
  useEffect(() => {
    if (cached) return;
    axios.get(`${process.env.REACT_APP_BACKEND_URL}/api/shop/download`).then((r) => { cached = r.data?.url || null; setUrl(cached); }).catch(() => setUrl(null));
  }, []);
  return url;
};

export const OfflineDownloadLink = ({ className, testid, icon = true }) => {
  const url = useOfflineUrl();
  return (
    <a href={url || "/download"} {...(url ? { download: "EasyBooksSetup.exe" } : {})} className={className} data-testid={testid}>
      {icon && <Download className="h-4 w-4" />}Download offline software (Windows)
    </a>
  );
};
