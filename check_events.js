console.log('Checking TwinSystem initialization...');

setTimeout(() => {
    const slider = document.getElementById('twin-aerogel');
    const val = document.getElementById('twin-aerogel-val');
    
    console.log('slider element:', slider);
    console.log('val element:', val);
    
    if (slider) {
        console.log('slider value:', slider.value);
        console.log('slider event listeners:', slider._eventListeners || 'No _eventListeners property');
        
        slider.value = '65';
        slider.dispatchEvent(new Event('input', { bubbles: true }));
        
        console.log('After setting value:', val ? val.textContent : 'val is null');
    }
}, 1000);
