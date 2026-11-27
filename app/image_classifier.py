"""Zero-shot image classification with OpenAI CLIP (free, runs locally on CPU).

Besides the three real categories we include an 'uninformative' class
(group photos, people sitting in a hall, ...). When it wins, the image alone
cannot tell us the category and the row text must decide.
"""
import torch
from transformers import CLIPModel, CLIPProcessor

PROMPTS = {
    "medical": [
        "a doctor examining a patient",
        "a person getting a vaccination injection in the arm",
        "a nurse measuring blood pressure",
        "a blood sugar test with a glucometer",
        "an eye examination with optometry equipment",
        "a dental check-up",
        "a medical health camp with doctors",
        "a physiotherapy session",
        "a patient lying on a hospital bed",
        "medical equipment and medicines on a table",
        "a person standing on a weighing scale for a BMI check",
    ],
    "sports": [
        "people playing cricket",
        "people playing badminton",
        "people playing football",
        "a walkathon with many people walking on a road",
        "a group of people riding bicycles in a cyclothon",
        "a sports tournament",
        "people exercising or doing yoga",
        "a sports trophy and medal ceremony",
        "people swimming in a pool",
        "people playing carrom or table tennis",
        "a sports team posing on a playground",
        "people hiking or trekking on a mountain trail",
        "people running a race outdoors",
    ],
    "cleaning": [
        "people cleaning the street",
        "volunteers sweeping the floor with brooms",
        "people collecting garbage in bags",
        "a cleanliness drive by volunteers",
        "people washing and scrubbing a building",
        "dustbins and waste collection",
        "workers cleaning a hall or mosque",
    ],
    "uninformative": [
        "a group photo of people standing together",
        "people sitting in a meeting",
        "a crowd of people sitting in a hall",
        "people posing for the camera",
        "people listening to a lecture",
        "men talking to each other in a room",
        "people looking at posters displayed on a wall",
        "an exhibition of posters and charts",
        "a man giving a speech with a microphone",
        "a poster or banner with text",
    ],
}


def _feats(out):
    """transformers v4 returns a tensor, v5 returns an output object holding the projected features."""
    return out if hasattr(out, "norm") else out.pooler_output


class ImageClassifier:
    def __init__(self, model_name: str):
        try:   # normal load: also checks online for a newer model version
            self.model = CLIPModel.from_pretrained(model_name).eval()
            self.processor = CLIPProcessor.from_pretrained(model_name)
        except Exception:
            # no internet / check failed -> use the copy already saved on this PC
            self.model = CLIPModel.from_pretrained(model_name, local_files_only=True).eval()
            self.processor = CLIPProcessor.from_pretrained(model_name, local_files_only=True)
        self.classes = list(PROMPTS)
        texts, self._owner = [], []
        for ci, c in enumerate(self.classes):
            for p in PROMPTS[c]:
                texts.append(p)
                self._owner.append(ci)
        with torch.no_grad():
            tin = self.processor(text=texts, return_tensors="pt", padding=True)
            tf = _feats(self.model.get_text_features(**tin))
            self._text_feats = tf / tf.norm(dim=-1, keepdim=True)
        self._owner = torch.tensor(self._owner)

    @torch.no_grad()
    def classify(self, pil_image) -> dict:
        inp = self.processor(images=pil_image, return_tensors="pt")
        f = _feats(self.model.get_image_features(**inp))
        f = f / f.norm(dim=-1, keepdim=True)
        logits = (f @ self._text_feats.T)[0] * self.model.logit_scale.exp()
        # per-class score = logsumexp over that class's prompts
        cls_logits = torch.stack([
            torch.logsumexp(logits[self._owner == i], dim=0) - torch.log(torch.tensor(float((self._owner == i).sum())))
            for i in range(len(self.classes))
        ])
        probs = cls_logits.softmax(dim=0).tolist()
        out = {c: round(p, 3) for c, p in zip(self.classes, probs)}
        best = max(out, key=out.get)
        del inp, f, logits
        return {"probs": out, "label": best, "confidence": out[best]}
