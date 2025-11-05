import { BounceLoader } from "react-spinners";


export default function Loading() {
  return (
    <div style={{ display:"grid", placeItems:"center", minHeight: 120 }}>
      <BounceLoader color="#768E71" />
    </div>
  );
}