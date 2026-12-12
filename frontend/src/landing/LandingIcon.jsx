const paths = {
  arrow: "M4 12h15m-6-6 6 6-6 6",
  mic: "M9 5a3 3 0 1 1 6 0v7a3 3 0 1 1-6 0V5Zm-4 6v1a7 7 0 0 0 14 0v-1m-7 8v3",
  receipt: "m5 3 2 1.5L9 3l3 1.5L15 3l2 1.5L19 3v18l-2-1.5-2 1.5-3-1.5L9 21l-2-1.5L5 21V3Zm4 6h6m-6 4h6m-6 4h3",
  coins: "M13 7c0 1.7-2.5 3-5.5 3S2 8.7 2 7s2.5-3 5.5-3S13 5.3 13 7Zm0 0v4c0 1.7-2.5 3-5.5 3S2 12.7 2 11V7m0 4v4c0 1.7 2.5 3 5.5 3 1.2 0 2.3-.2 3.2-.6M22 13c0 1.7-2.5 3-5.5 3S11 14.7 11 13s2.5-3 5.5-3 5.5 1.3 5.5 3Zm0 0v4c0 1.7-2.5 3-5.5 3S11 18.7 11 17v-4",
  undo: "M4 4v6h6m-6 0 3.6-3.6A7 7 0 1 1 8 17.7",
  review: "M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6Zm12.5 0a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0Z",
  check: "m4 12 5 5L20 6",
  bolt: "m13 2-9 12h7l-1 8 10-13h-7l1-7Z",
  shop: "M3 10h18l-2-6H5l-2 6Zm0 0v2a2 2 0 0 0 4 0 2.5 2.5 0 0 0 5 0 2.5 2.5 0 0 0 5 0 2 2 0 0 0 4 0v-2m-2 4v6H5v-6m5 6v-4h4v4",
  book: "M12 6c-3-2-6-2-9-1v14c3-1 6-1 9 1 3-2 6-2 9-1V5c-3-1-6-1-9 1Zm0 0v14",
};

export default function LandingIcon({ name }) {
  return (
    <svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
      <path d={paths[name]} />
    </svg>
  );
}
