"use client";

import { useRef, useState } from "react";

import type { Listing } from "@/lib/types";

import { Photo } from "./photo";

const SIDE = 3;

export function Gallery({ listing }: { listing: Listing }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const strip = useRef<HTMLDivElement>(null);
  const [isOpen, setOpen] = useState(false);
  const total = Math.max(listing.image_urls.length, 1);
  const indexes = [...Array(total).keys()];

  function show(index: number) {
    setOpen(true);
    dialog.current?.showModal();
    // Chờ React vẽ dải ảnh rồi mới cuộn tới ảnh được bấm.
    requestAnimationFrame(() => move(index, "instant"));
  }
  function move(index: number, behavior: ScrollBehavior = "smooth") {
    const box = strip.current;
    const target = box?.children[index] as HTMLElement | undefined;
    if (box && target) box.scrollTo({ left: target.offsetLeft - box.offsetLeft - 16, behavior });
  }
  function step(change: number) {
    const box = strip.current;
    if (box) move(Math.round(box.scrollLeft / box.clientWidth) + change);
  }
  return (
    <>
      <div className="shots">
        {indexes.slice(0, SIDE).map((index) => (
          <button key={index} type="button" onClick={() => show(index)}>
            <Photo listing={listing} index={index} alt={`Ảnh ${index + 1} của tin`} />
            {index === SIDE - 1 && total > SIDE && <span className="more">Xem {total} ảnh</span>}
          </button>
        ))}
      </div>
      <dialog
        ref={dialog}
        className="wide"
        aria-label="Ảnh của tin"
        onClose={() => setOpen(false)}
        onKeyDown={(event) => {
          if (event.key === "ArrowRight") step(1);
          if (event.key === "ArrowLeft") step(-1);
        }}
      >
        <div className="dlghead">
          <b>{total} ảnh</b>
          <div className="row">
            <button type="button" className="btn" onClick={() => step(-1)}>
              Ảnh trước
            </button>
            <button type="button" className="btn" onClick={() => step(1)}>
              Ảnh sau
            </button>
            <button type="button" className="btn main" onClick={() => dialog.current?.close()}>
              Đóng
            </button>
          </div>
        </div>
        <div className="strip" ref={strip}>
          {isOpen &&
            indexes.map((index) => (
              <div key={index}>
                <Photo listing={listing} index={index} alt={`Ảnh ${index + 1} của tin`} />
              </div>
            ))}
        </div>
      </dialog>
    </>
  );
}
