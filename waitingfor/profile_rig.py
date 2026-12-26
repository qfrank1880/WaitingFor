"""Shoulder and hair layers for the rightward sprint in the courier skin."""
from math import sin
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QPixmap, QPainter
from .motion import path, joint, ink, grad

# Curves in the native square atlas cells. Keep the leading hand on the
# body layer, even where it nearly touches the cheek.
_BODY={
    ('courier',4):(200,178,'M79 314 L98 250 L119 235 L117 224 L137 220 Q120 205 135 201 L136 194 Q165 187 190 178 L207 178 L227 186 L239 180 L246 175 L290 182 L310 314 Z'),
    ('courier',5):(201,179,'M92 314 L128 254 L129 221 L161 205 Q181 189 192 180 L207 181 L221 192 L238 189 L264 212 L275 314 Z'),
    ('courier',6):(200,179,'M70 314 L87 233 L121 230 L123 216 L138 211 Q124 202 141 195 Q173 184 194 181 L213 181 L229 189 L252 175 L307 184 L309 314 Z'),
    ('courier',7):(199,180,'M115 314 L128 258 L140 240 L139 221 Q158 211 171 203 L192 183 L201 181 L218 188 L234 190 L260 180 L305 314 Z'),
    ('hurry',6):(214,186,'M68 314 L88 248 L110 243 L110 227 L141 216 L139 195 C163 188 189 187 208 183 L226 192 L238 200 L260 188 L288 182 L310 314 Z'),
    ('hurry',7):(221,187,'M99 314 L115 243 L126 237 L126 221 Q145 212 183 205 Q204 199 211 188 L225 191 L242 197 L258 194 L302 192 L310 314 Z'),
}

# The fixed plate carries the entire veil and the hair outline, down to the
# four curled tips. Only the bit hidden under the changing shoulder is filled.
_HEAD=('M0 0 L314 0 L314 187 L247 184 Q245 191 224 193 L210 183 '
       'L199 177 L188 176 Q177 186 155 204 L126 220 L126 248 '
       'L92 255 L0 256 Z')


def _part(cel,mask,head=False):
    surface=QPixmap(cel.size())
    surface.fill(Qt.transparent)
    with QPainter(surface) as p:
        p.setRenderHints(QPainter.SmoothPixmapTransform|QPainter.Antialiasing)
        p.scale(cel.width()/313.5,cel.height()/313.5)
        if head:
            ink(p,'M98 181 C142 177 153 198 177 177 L171 216 C148 220 121 231 135 245 C116 244 109 227 118 214 Q107 218 98 181 Z',
                grad(100,183,124,242,'#412432','#684650','#50333e'),'#462e37',.9)
            ink(p,'M106 195 Q148 162 194 163 L222 187 Q197 216 164 218 Q125 225 118 235 Q108 222 106 195 Z',
                grad(133,177,154,226,'#382330','#53343f','#68464d'))
        p.setClipPath(path(mask))
        p.drawPixmap(QRectF(0,0,313.5,313.5),cel,QRectF(cel.rect()))
    return surface


def _draw(q,surface):
    q.drawPixmap(QRectF(0,0,313.5,313.5),surface,QRectF(surface.rect()))


class ProfileRig:
    def __init__(self,skin):
        self.head=_part(skin.courier[5],_HEAD,True)
        self.bodies={k:_part(getattr(skin,k[0])[k[1]],cfg[2]) for k,cfg in _BODY.items()}

    def paint(self,q,key,step):
        # This local space is always courier[5]. Frame selection does not
        # enter the head transform. The lock tips follow the delayed head pitch.
        q.save()
        joint(q,200,179,1.15*sin(2*step-.58))
        _draw(q,self.head)
        q.restore()
        q.save()
        nx,ny,_=_BODY[key]
        q.translate(201,178)
        q.translate(-nx,-ny)
        _draw(q,self.bodies[key])
        q.restore()
        # One short lock stays in front of the shoulder as the sleeve swings
        # underneath. Hinge it at the nape, following the beat a little later.
        q.save()
        joint(q,182,172,1.8*sin(2*step-1.1))
        ink(q,'M118 196 C139 174 163 190 183 168 C178 189 144 194 129 195 Q121 197 118 196 Z',
            grad(155,175,158,195,'#49303a','#67464e','#563640'))
        ink(q,'M119 196 C136 194 174 192 183 168',Qt.NoBrush,'#52343d',1.1)
        q.restore()
