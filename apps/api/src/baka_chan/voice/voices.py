"""Voice names from the EmpirioLabs Qwen3.8 Omni Flash Realtime model page."""

from dataclasses import dataclass
from typing import Literal

DEFAULT_QWEN_VOICE = "Tina"


@dataclass(frozen=True)
class Voice:
    name: str
    description: str
    gender: Literal["female", "male"] | None = None


# https://docs.empiriolabs.ai/models/qwen3-8-omni-flash-realtime
# Descriptions and explicitly documented genders follow Alibaba's same-model list:
# https://www.alibabacloud.com/help/en/model-studio/omni-voice-list
QWEN_VOICES = (
    Voice("Tina", "Warm, sweet, and articulate"),
    Voice("Cindy", "Sweet and conversational", "female"),
    Voice("Liora Mira", "Gentle and warm"),
    Voice("Raymond", "Clear and relaxed", "male"),
    Voice("Zane", "Charismatic and engaging"),
    Voice("Katerina", "Resonant and commanding"),
    Voice("Ryan", "Energetic and dramatic"),
    Voice("Mia", "Soothing and unhurried"),
    Voice("Cici", "Lively with a soft tone", "female"),
    Voice("Theo Calm", "Calm and reassuring"),
    Voice("Serena", "Gentle and youthful", "female"),
    Voice("Maia", "Thoughtful and gentle"),
    Voice("Evan", "Youthful and endearing"),
    Voice("Qiao", "Sweet and expressive", "female"),
    Voice("Momo", "Playful and cheerful"),
    Voice("Wil", "Youthful and conversational", "male"),
    Voice("Angel", "Sweet with a light Taiwanese accent"),
    Voice("Li Cassian", "Measured and restrained"),
    Voice("Joyner", "Animated and down-to-earth"),
    Voice("Gold", "West Coast rap style"),
    Voice("Jennifer", "Polished American delivery", "female"),
    Voice("Aiden", "Youthful American delivery", "male"),
    Voice("Mione", "Poised British delivery", "female"),
    Voice("Sunny", "Warm and sweet", "female"),
    Voice("Dylan", "Youthful with a Beijing accent"),
    Voice("Eric", "Lively with a Chengdu accent", "male"),
    Voice("Peter", "Theatrical Tianjin delivery"),
    Voice("Joseph Chen", "Warm and nostalgic"),
    Voice("Marcus", "Deep and sincere"),
    Voice("Li", "Gruff with a Nanjing accent", "male"),
    Voice("Rocky", "Witty and conversational"),
    Voice("Kiki", "Sweet Hong Kong delivery", "female"),
    Voice("Sohee", "Warm and expressive", "female"),
    Voice("Eliška", "Warm Central European delivery"),
    Voice("Alek", "Reserved with a warm undertone"),
    Voice("Arda", "Crisp with a midrange pitch"),
    Voice("Dolce", "Laid-back Italian delivery", "male"),
    Voice("Lenn", "Measured German delivery", "male"),
    Voice("Ono Anna", "Bright and playful"),
    Voice("Sonrisa", "Warm, outgoing Latin American delivery", "female"),
    Voice("Bodega", "Warm, enthusiastic Spanish delivery", "male"),
    Voice("Andre", "Natural and steady", "male"),
    Voice("Radio Gol", "Expressive sports commentary"),
    Voice("Rizky", "Distinctive Indonesian delivery", "male"),
    Voice("Roya", "Sporty and spirited", "female"),
    Voice("Hana", "Mature Vietnamese delivery", "female"),
    Voice("Jakub", "Charismatic Polish delivery", "male"),
    Voice("Griet", "Mature, artistic Dutch delivery", "female"),
    Voice("Marina", "Youthful and cosmopolitan", "female"),
    Voice("Siiri", "Gentle with a calm pace"),
    Voice("Ingrid", "Mature Norwegian delivery", "female"),
    Voice("Sigga", "Thoughtful Icelandic delivery", "female"),
    Voice("Bea", "Sweet Filipino delivery", "female"),
    Voice("Chloe", "Conversational Malaysian delivery"),
    Voice("Emilien", "Warm French delivery", "male"),
    Voice("longanlingxin", "Warm and empathetic"),
)

QWEN_VOICE_NAMES = frozenset(voice.name for voice in QWEN_VOICES)
