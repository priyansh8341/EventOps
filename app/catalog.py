"""Demo activation catalogue. Describes experiences; does not generate media."""
CATALOG = [
    dict(id='portrait', name='AI Portrait Studio', kind='Photo experience', zone='Creative · A1', required=True, description='Portrait experience check-in and visitor progress tracking. Image generation is not connected in this demo.', aliases=['portrait', 'ai portrait']),
    dict(id='motion', name='Motion Experience', kind='Motion capture', zone='Creative · A2', required=True, description='Track visits to the motion video experience. Capture hardware and video processing are not connected.', aliases=['motion', 'glambot']),
    dict(id='discovery', name='Discovery Lab', kind='Product discovery', zone='Explore · B1', required=True, description='Record participation in the hands-on discovery station.', aliases=['discovery', 'lab']),
    dict(id='vr', name='Immersive VR Arena', kind='Virtual reality', zone='Explore · B2', required=True, description='Track participation in the virtual reality experience. VR hardware is external to EventOps.', aliases=['vr', 'virtual reality']),
    dict(id='reaction', name='Reaction Challenge', kind='Interactive game', zone='Play · C1', required=True, description='Track visits to the reaction game. Gameplay scores and leaderboards are not recorded.', aliases=['reaction', 'reaction challenge']),
    dict(id='quiz', name='Knowledge Quest', kind='Knowledge experience', zone='Play · C2', required=True, description='Record quiz station participation. Quiz responses and scores are not recorded.', aliases=['quiz', 'knowledge quest']),
    dict(id='destination', name='Destination Photo Booth', kind='Photo experience', zone='Creative · A3', required=True, description='Track visits to the destination photo experience. Background compositing is not connected.', aliases=['destination', 'destination photo']),
    dict(id='prize-hub', name='Prize & Raffle Hub', kind='Reward collection', zone='Rewards · D1', required=False, description='Optional reward station. Eligibility requires all seven required activations; prize redemption and raffle draws are not implemented.', aliases=['prize hub', 'reward station', 'raffle hub']),
]
BY_ID = {item['id']: item for item in CATALOG}

def metadata(booth):
    item = BY_ID.get(booth.id, {})
    return dict(kind=item.get('kind', 'Experience'), zone=item.get('zone', 'Not assigned'), description=item.get('description', 'Visitor check-in and progress tracking.'), aliases=item.get('aliases', []))
