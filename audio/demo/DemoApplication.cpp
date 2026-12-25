#include "DemoComponent.h"

#include <memory>

namespace ragbaar::audio::demo
{

class DemoWindow final : public juce::DocumentWindow
{
public:
    DemoWindow()
        : juce::DocumentWindow("Ragbaar Audio Engine Test",
                               juce::Colour::fromRGB(19, 25, 35),
                               juce::DocumentWindow::allButtons)
    {
        setUsingNativeTitleBar(true);
        setResizable(true, true);
        setContentOwned(new DemoComponent(), true);
        centreWithSize(getWidth(), getHeight());
        setVisible(true);
    }

    void closeButtonPressed() override
    {
        juce::JUCEApplication::getInstance()->systemRequestedQuit();
    }
};

class DemoApplication final : public juce::JUCEApplication
{
public:
    const juce::String getApplicationName() override
    {
        return "Ragbaar Audio Engine Test";
    }

    const juce::String getApplicationVersion() override
    {
        return "0.1.0";
    }

    void initialise(const juce::String&) override
    {
        window_ = std::make_unique<DemoWindow>();
    }

    void shutdown() override
    {
        window_.reset();
    }

    void systemRequestedQuit() override
    {
        quit();
    }

private:
    std::unique_ptr<DemoWindow> window_;
};

} // namespace ragbaar::audio::demo

START_JUCE_APPLICATION(ragbaar::audio::demo::DemoApplication)
