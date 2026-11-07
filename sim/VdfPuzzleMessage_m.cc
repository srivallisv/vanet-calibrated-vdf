//
// Generated file, do not edit! Created by opp_msgtool 6.0 from VdfPuzzleMessage.msg.
//

// Disable warnings about unused variables, empty switch stmts, etc:
#ifdef _MSC_VER
#  pragma warning(disable:4101)
#  pragma warning(disable:4065)
#endif

#if defined(__clang__)
#  pragma clang diagnostic ignored "-Wshadow"
#  pragma clang diagnostic ignored "-Wconversion"
#  pragma clang diagnostic ignored "-Wunused-parameter"
#  pragma clang diagnostic ignored "-Wc++98-compat"
#  pragma clang diagnostic ignored "-Wunreachable-code-break"
#  pragma clang diagnostic ignored "-Wold-style-cast"
#elif defined(__GNUC__)
#  pragma GCC diagnostic ignored "-Wshadow"
#  pragma GCC diagnostic ignored "-Wconversion"
#  pragma GCC diagnostic ignored "-Wunused-parameter"
#  pragma GCC diagnostic ignored "-Wold-style-cast"
#  pragma GCC diagnostic ignored "-Wsuggest-attribute=noreturn"
#  pragma GCC diagnostic ignored "-Wfloat-conversion"
#endif

#include <iostream>
#include <sstream>
#include <memory>
#include <type_traits>
#include "VdfPuzzleMessage_m.h"

namespace omnetpp {

// Template pack/unpack rules. They are declared *after* a1l type-specific pack functions for multiple reasons.
// They are in the omnetpp namespace, to allow them to be found by argument-dependent lookup via the cCommBuffer argument

// Packing/unpacking an std::vector
template<typename T, typename A>
void doParsimPacking(omnetpp::cCommBuffer *buffer, const std::vector<T,A>& v)
{
    int n = v.size();
    doParsimPacking(buffer, n);
    for (int i = 0; i < n; i++)
        doParsimPacking(buffer, v[i]);
}

template<typename T, typename A>
void doParsimUnpacking(omnetpp::cCommBuffer *buffer, std::vector<T,A>& v)
{
    int n;
    doParsimUnpacking(buffer, n);
    v.resize(n);
    for (int i = 0; i < n; i++)
        doParsimUnpacking(buffer, v[i]);
}

// Packing/unpacking an std::list
template<typename T, typename A>
void doParsimPacking(omnetpp::cCommBuffer *buffer, const std::list<T,A>& l)
{
    doParsimPacking(buffer, (int)l.size());
    for (typename std::list<T,A>::const_iterator it = l.begin(); it != l.end(); ++it)
        doParsimPacking(buffer, (T&)*it);
}

template<typename T, typename A>
void doParsimUnpacking(omnetpp::cCommBuffer *buffer, std::list<T,A>& l)
{
    int n;
    doParsimUnpacking(buffer, n);
    for (int i = 0; i < n; i++) {
        l.push_back(T());
        doParsimUnpacking(buffer, l.back());
    }
}

// Packing/unpacking an std::set
template<typename T, typename Tr, typename A>
void doParsimPacking(omnetpp::cCommBuffer *buffer, const std::set<T,Tr,A>& s)
{
    doParsimPacking(buffer, (int)s.size());
    for (typename std::set<T,Tr,A>::const_iterator it = s.begin(); it != s.end(); ++it)
        doParsimPacking(buffer, *it);
}

template<typename T, typename Tr, typename A>
void doParsimUnpacking(omnetpp::cCommBuffer *buffer, std::set<T,Tr,A>& s)
{
    int n;
    doParsimUnpacking(buffer, n);
    for (int i = 0; i < n; i++) {
        T x;
        doParsimUnpacking(buffer, x);
        s.insert(x);
    }
}

// Packing/unpacking an std::map
template<typename K, typename V, typename Tr, typename A>
void doParsimPacking(omnetpp::cCommBuffer *buffer, const std::map<K,V,Tr,A>& m)
{
    doParsimPacking(buffer, (int)m.size());
    for (typename std::map<K,V,Tr,A>::const_iterator it = m.begin(); it != m.end(); ++it) {
        doParsimPacking(buffer, it->first);
        doParsimPacking(buffer, it->second);
    }
}

template<typename K, typename V, typename Tr, typename A>
void doParsimUnpacking(omnetpp::cCommBuffer *buffer, std::map<K,V,Tr,A>& m)
{
    int n;
    doParsimUnpacking(buffer, n);
    for (int i = 0; i < n; i++) {
        K k; V v;
        doParsimUnpacking(buffer, k);
        doParsimUnpacking(buffer, v);
        m[k] = v;
    }
}

// Default pack/unpack function for arrays
template<typename T>
void doParsimArrayPacking(omnetpp::cCommBuffer *b, const T *t, int n)
{
    for (int i = 0; i < n; i++)
        doParsimPacking(b, t[i]);
}

template<typename T>
void doParsimArrayUnpacking(omnetpp::cCommBuffer *b, T *t, int n)
{
    for (int i = 0; i < n; i++)
        doParsimUnpacking(b, t[i]);
}

// Default rule to prevent compiler from choosing base class' doParsimPacking() function
template<typename T>
void doParsimPacking(omnetpp::cCommBuffer *, const T& t)
{
    throw omnetpp::cRuntimeError("Parsim error: No doParsimPacking() function for type %s", omnetpp::opp_typename(typeid(t)));
}

template<typename T>
void doParsimUnpacking(omnetpp::cCommBuffer *, T& t)
{
    throw omnetpp::cRuntimeError("Parsim error: No doParsimUnpacking() function for type %s", omnetpp::opp_typename(typeid(t)));
}

}  // namespace omnetpp

namespace vanet_c1c2 {

Register_Class(VdfPuzzleMessage)

VdfPuzzleMessage::VdfPuzzleMessage(const char *name, short kind) : ::omnetpp::cPacket(name, kind)
{
}

VdfPuzzleMessage::VdfPuzzleMessage(const VdfPuzzleMessage& other) : ::omnetpp::cPacket(other)
{
    copy(other);
}

VdfPuzzleMessage::~VdfPuzzleMessage()
{
}

VdfPuzzleMessage& VdfPuzzleMessage::operator=(const VdfPuzzleMessage& other)
{
    if (this == &other) return *this;
    ::omnetpp::cPacket::operator=(other);
    copy(other);
    return *this;
}

void VdfPuzzleMessage::copy(const VdfPuzzleMessage& other)
{
    this->puzzleId = other.puzzleId;
    this->rsuId = other.rsuId;
    this->rsuMacAddress = other.rsuMacAddress;
    this->sendTime = other.sendTime;
    this->difficultyT = other.difficultyT;
    this->challengeX = other.challengeX;
    this->rsuDensity = other.rsuDensity;
    this->meanSpeed = other.meanSpeed;
    this->threatLevel = other.threatLevel;
    this->isCalibration_ = other.isCalibration_;
    this->calibSeq = other.calibSeq;
    this->vehicleMacAddress = other.vehicleMacAddress;
    this->targetPhysId = other.targetPhysId;
}

void VdfPuzzleMessage::parsimPack(omnetpp::cCommBuffer *b) const
{
    ::omnetpp::cPacket::parsimPack(b);
    doParsimPacking(b,this->puzzleId);
    doParsimPacking(b,this->rsuId);
    doParsimPacking(b,this->rsuMacAddress);
    doParsimPacking(b,this->sendTime);
    doParsimPacking(b,this->difficultyT);
    doParsimPacking(b,this->challengeX);
    doParsimPacking(b,this->rsuDensity);
    doParsimPacking(b,this->meanSpeed);
    doParsimPacking(b,this->threatLevel);
    doParsimPacking(b,this->isCalibration_);
    doParsimPacking(b,this->calibSeq);
    doParsimPacking(b,this->vehicleMacAddress);
    doParsimPacking(b,this->targetPhysId);
}

void VdfPuzzleMessage::parsimUnpack(omnetpp::cCommBuffer *b)
{
    ::omnetpp::cPacket::parsimUnpack(b);
    doParsimUnpacking(b,this->puzzleId);
    doParsimUnpacking(b,this->rsuId);
    doParsimUnpacking(b,this->rsuMacAddress);
    doParsimUnpacking(b,this->sendTime);
    doParsimUnpacking(b,this->difficultyT);
    doParsimUnpacking(b,this->challengeX);
    doParsimUnpacking(b,this->rsuDensity);
    doParsimUnpacking(b,this->meanSpeed);
    doParsimUnpacking(b,this->threatLevel);
    doParsimUnpacking(b,this->isCalibration_);
    doParsimUnpacking(b,this->calibSeq);
    doParsimUnpacking(b,this->vehicleMacAddress);
    doParsimUnpacking(b,this->targetPhysId);
}

int VdfPuzzleMessage::getPuzzleId() const
{
    return this->puzzleId;
}

void VdfPuzzleMessage::setPuzzleId(int puzzleId)
{
    this->puzzleId = puzzleId;
}

int VdfPuzzleMessage::getRsuId() const
{
    return this->rsuId;
}

void VdfPuzzleMessage::setRsuId(int rsuId)
{
    this->rsuId = rsuId;
}

long VdfPuzzleMessage::getRsuMacAddress() const
{
    return this->rsuMacAddress;
}

void VdfPuzzleMessage::setRsuMacAddress(long rsuMacAddress)
{
    this->rsuMacAddress = rsuMacAddress;
}

::omnetpp::simtime_t VdfPuzzleMessage::getSendTime() const
{
    return this->sendTime;
}

void VdfPuzzleMessage::setSendTime(::omnetpp::simtime_t sendTime)
{
    this->sendTime = sendTime;
}

int VdfPuzzleMessage::getDifficultyT() const
{
    return this->difficultyT;
}

void VdfPuzzleMessage::setDifficultyT(int difficultyT)
{
    this->difficultyT = difficultyT;
}

const char * VdfPuzzleMessage::getChallengeX() const
{
    return this->challengeX.c_str();
}

void VdfPuzzleMessage::setChallengeX(const char * challengeX)
{
    this->challengeX = challengeX;
}

double VdfPuzzleMessage::getRsuDensity() const
{
    return this->rsuDensity;
}

void VdfPuzzleMessage::setRsuDensity(double rsuDensity)
{
    this->rsuDensity = rsuDensity;
}

double VdfPuzzleMessage::getMeanSpeed() const
{
    return this->meanSpeed;
}

void VdfPuzzleMessage::setMeanSpeed(double meanSpeed)
{
    this->meanSpeed = meanSpeed;
}

double VdfPuzzleMessage::getThreatLevel() const
{
    return this->threatLevel;
}

void VdfPuzzleMessage::setThreatLevel(double threatLevel)
{
    this->threatLevel = threatLevel;
}

bool VdfPuzzleMessage::isCalibration() const
{
    return this->isCalibration_;
}

void VdfPuzzleMessage::setIsCalibration(bool isCalibration)
{
    this->isCalibration_ = isCalibration;
}

int VdfPuzzleMessage::getCalibSeq() const
{
    return this->calibSeq;
}

void VdfPuzzleMessage::setCalibSeq(int calibSeq)
{
    this->calibSeq = calibSeq;
}

long VdfPuzzleMessage::getVehicleMacAddress() const
{
    return this->vehicleMacAddress;
}

void VdfPuzzleMessage::setVehicleMacAddress(long vehicleMacAddress)
{
    this->vehicleMacAddress = vehicleMacAddress;
}

const char * VdfPuzzleMessage::getTargetPhysId() const
{
    return this->targetPhysId.c_str();
}

void VdfPuzzleMessage::setTargetPhysId(const char * targetPhysId)
{
    this->targetPhysId = targetPhysId;
}

class VdfPuzzleMessageDescriptor : public omnetpp::cClassDescriptor
{
  private:
    mutable const char **propertyNames;
    enum FieldConstants {
        FIELD_puzzleId,
        FIELD_rsuId,
        FIELD_rsuMacAddress,
        FIELD_sendTime,
        FIELD_difficultyT,
        FIELD_challengeX,
        FIELD_rsuDensity,
        FIELD_meanSpeed,
        FIELD_threatLevel,
        FIELD_isCalibration,
        FIELD_calibSeq,
        FIELD_vehicleMacAddress,
        FIELD_targetPhysId,
    };
  public:
    VdfPuzzleMessageDescriptor();
    virtual ~VdfPuzzleMessageDescriptor();

    virtual bool doesSupport(omnetpp::cObject *obj) const override;
    virtual const char **getPropertyNames() const override;
    virtual const char *getProperty(const char *propertyName) const override;
    virtual int getFieldCount() const override;
    virtual const char *getFieldName(int field) const override;
    virtual int findField(const char *fieldName) const override;
    virtual unsigned int getFieldTypeFlags(int field) const override;
    virtual const char *getFieldTypeString(int field) const override;
    virtual const char **getFieldPropertyNames(int field) const override;
    virtual const char *getFieldProperty(int field, const char *propertyName) const override;
    virtual int getFieldArraySize(omnetpp::any_ptr object, int field) const override;
    virtual void setFieldArraySize(omnetpp::any_ptr object, int field, int size) const override;

    virtual const char *getFieldDynamicTypeString(omnetpp::any_ptr object, int field, int i) const override;
    virtual std::string getFieldValueAsString(omnetpp::any_ptr object, int field, int i) const override;
    virtual void setFieldValueAsString(omnetpp::any_ptr object, int field, int i, const char *value) const override;
    virtual omnetpp::cValue getFieldValue(omnetpp::any_ptr object, int field, int i) const override;
    virtual void setFieldValue(omnetpp::any_ptr object, int field, int i, const omnetpp::cValue& value) const override;

    virtual const char *getFieldStructName(int field) const override;
    virtual omnetpp::any_ptr getFieldStructValuePointer(omnetpp::any_ptr object, int field, int i) const override;
    virtual void setFieldStructValuePointer(omnetpp::any_ptr object, int field, int i, omnetpp::any_ptr ptr) const override;
};

Register_ClassDescriptor(VdfPuzzleMessageDescriptor)

VdfPuzzleMessageDescriptor::VdfPuzzleMessageDescriptor() : omnetpp::cClassDescriptor(omnetpp::opp_typename(typeid(vanet_c1c2::VdfPuzzleMessage)), "omnetpp::cPacket")
{
    propertyNames = nullptr;
}

VdfPuzzleMessageDescriptor::~VdfPuzzleMessageDescriptor()
{
    delete[] propertyNames;
}

bool VdfPuzzleMessageDescriptor::doesSupport(omnetpp::cObject *obj) const
{
    return dynamic_cast<VdfPuzzleMessage *>(obj)!=nullptr;
}

const char **VdfPuzzleMessageDescriptor::getPropertyNames() const
{
    if (!propertyNames) {
        static const char *names[] = {  nullptr };
        omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
        const char **baseNames = base ? base->getPropertyNames() : nullptr;
        propertyNames = mergeLists(baseNames, names);
    }
    return propertyNames;
}

const char *VdfPuzzleMessageDescriptor::getProperty(const char *propertyName) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    return base ? base->getProperty(propertyName) : nullptr;
}

int VdfPuzzleMessageDescriptor::getFieldCount() const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    return base ? 13+base->getFieldCount() : 13;
}

unsigned int VdfPuzzleMessageDescriptor::getFieldTypeFlags(int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldTypeFlags(field);
        field -= base->getFieldCount();
    }
    static unsigned int fieldTypeFlags[] = {
        FD_ISEDITABLE,    // FIELD_puzzleId
        FD_ISEDITABLE,    // FIELD_rsuId
        FD_ISEDITABLE,    // FIELD_rsuMacAddress
        FD_ISEDITABLE,    // FIELD_sendTime
        FD_ISEDITABLE,    // FIELD_difficultyT
        FD_ISEDITABLE,    // FIELD_challengeX
        FD_ISEDITABLE,    // FIELD_rsuDensity
        FD_ISEDITABLE,    // FIELD_meanSpeed
        FD_ISEDITABLE,    // FIELD_threatLevel
        FD_ISEDITABLE,    // FIELD_isCalibration
        FD_ISEDITABLE,    // FIELD_calibSeq
        FD_ISEDITABLE,    // FIELD_vehicleMacAddress
        FD_ISEDITABLE,    // FIELD_targetPhysId
    };
    return (field >= 0 && field < 13) ? fieldTypeFlags[field] : 0;
}

const char *VdfPuzzleMessageDescriptor::getFieldName(int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldName(field);
        field -= base->getFieldCount();
    }
    static const char *fieldNames[] = {
        "puzzleId",
        "rsuId",
        "rsuMacAddress",
        "sendTime",
        "difficultyT",
        "challengeX",
        "rsuDensity",
        "meanSpeed",
        "threatLevel",
        "isCalibration",
        "calibSeq",
        "vehicleMacAddress",
        "targetPhysId",
    };
    return (field >= 0 && field < 13) ? fieldNames[field] : nullptr;
}

int VdfPuzzleMessageDescriptor::findField(const char *fieldName) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    int baseIndex = base ? base->getFieldCount() : 0;
    if (strcmp(fieldName, "puzzleId") == 0) return baseIndex + 0;
    if (strcmp(fieldName, "rsuId") == 0) return baseIndex + 1;
    if (strcmp(fieldName, "rsuMacAddress") == 0) return baseIndex + 2;
    if (strcmp(fieldName, "sendTime") == 0) return baseIndex + 3;
    if (strcmp(fieldName, "difficultyT") == 0) return baseIndex + 4;
    if (strcmp(fieldName, "challengeX") == 0) return baseIndex + 5;
    if (strcmp(fieldName, "rsuDensity") == 0) return baseIndex + 6;
    if (strcmp(fieldName, "meanSpeed") == 0) return baseIndex + 7;
    if (strcmp(fieldName, "threatLevel") == 0) return baseIndex + 8;
    if (strcmp(fieldName, "isCalibration") == 0) return baseIndex + 9;
    if (strcmp(fieldName, "calibSeq") == 0) return baseIndex + 10;
    if (strcmp(fieldName, "vehicleMacAddress") == 0) return baseIndex + 11;
    if (strcmp(fieldName, "targetPhysId") == 0) return baseIndex + 12;
    return base ? base->findField(fieldName) : -1;
}

const char *VdfPuzzleMessageDescriptor::getFieldTypeString(int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldTypeString(field);
        field -= base->getFieldCount();
    }
    static const char *fieldTypeStrings[] = {
        "int",    // FIELD_puzzleId
        "int",    // FIELD_rsuId
        "long",    // FIELD_rsuMacAddress
        "omnetpp::simtime_t",    // FIELD_sendTime
        "int",    // FIELD_difficultyT
        "string",    // FIELD_challengeX
        "double",    // FIELD_rsuDensity
        "double",    // FIELD_meanSpeed
        "double",    // FIELD_threatLevel
        "bool",    // FIELD_isCalibration
        "int",    // FIELD_calibSeq
        "long",    // FIELD_vehicleMacAddress
        "string",    // FIELD_targetPhysId
    };
    return (field >= 0 && field < 13) ? fieldTypeStrings[field] : nullptr;
}

const char **VdfPuzzleMessageDescriptor::getFieldPropertyNames(int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldPropertyNames(field);
        field -= base->getFieldCount();
    }
    switch (field) {
        default: return nullptr;
    }
}

const char *VdfPuzzleMessageDescriptor::getFieldProperty(int field, const char *propertyName) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldProperty(field, propertyName);
        field -= base->getFieldCount();
    }
    switch (field) {
        default: return nullptr;
    }
}

int VdfPuzzleMessageDescriptor::getFieldArraySize(omnetpp::any_ptr object, int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldArraySize(object, field);
        field -= base->getFieldCount();
    }
    VdfPuzzleMessage *pp = omnetpp::fromAnyPtr<VdfPuzzleMessage>(object); (void)pp;
    switch (field) {
        default: return 0;
    }
}

void VdfPuzzleMessageDescriptor::setFieldArraySize(omnetpp::any_ptr object, int field, int size) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount()){
            base->setFieldArraySize(object, field, size);
            return;
        }
        field -= base->getFieldCount();
    }
    VdfPuzzleMessage *pp = omnetpp::fromAnyPtr<VdfPuzzleMessage>(object); (void)pp;
    switch (field) {
        default: throw omnetpp::cRuntimeError("Cannot set array size of field %d of class 'VdfPuzzleMessage'", field);
    }
}

const char *VdfPuzzleMessageDescriptor::getFieldDynamicTypeString(omnetpp::any_ptr object, int field, int i) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldDynamicTypeString(object,field,i);
        field -= base->getFieldCount();
    }
    VdfPuzzleMessage *pp = omnetpp::fromAnyPtr<VdfPuzzleMessage>(object); (void)pp;
    switch (field) {
        default: return nullptr;
    }
}

std::string VdfPuzzleMessageDescriptor::getFieldValueAsString(omnetpp::any_ptr object, int field, int i) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldValueAsString(object,field,i);
        field -= base->getFieldCount();
    }
    VdfPuzzleMessage *pp = omnetpp::fromAnyPtr<VdfPuzzleMessage>(object); (void)pp;
    switch (field) {
        case FIELD_puzzleId: return long2string(pp->getPuzzleId());
        case FIELD_rsuId: return long2string(pp->getRsuId());
        case FIELD_rsuMacAddress: return long2string(pp->getRsuMacAddress());
        case FIELD_sendTime: return simtime2string(pp->getSendTime());
        case FIELD_difficultyT: return long2string(pp->getDifficultyT());
        case FIELD_challengeX: return oppstring2string(pp->getChallengeX());
        case FIELD_rsuDensity: return double2string(pp->getRsuDensity());
        case FIELD_meanSpeed: return double2string(pp->getMeanSpeed());
        case FIELD_threatLevel: return double2string(pp->getThreatLevel());
        case FIELD_isCalibration: return bool2string(pp->isCalibration());
        case FIELD_calibSeq: return long2string(pp->getCalibSeq());
        case FIELD_vehicleMacAddress: return long2string(pp->getVehicleMacAddress());
        case FIELD_targetPhysId: return oppstring2string(pp->getTargetPhysId());
        default: return "";
    }
}

void VdfPuzzleMessageDescriptor::setFieldValueAsString(omnetpp::any_ptr object, int field, int i, const char *value) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount()){
            base->setFieldValueAsString(object, field, i, value);
            return;
        }
        field -= base->getFieldCount();
    }
    VdfPuzzleMessage *pp = omnetpp::fromAnyPtr<VdfPuzzleMessage>(object); (void)pp;
    switch (field) {
        case FIELD_puzzleId: pp->setPuzzleId(string2long(value)); break;
        case FIELD_rsuId: pp->setRsuId(string2long(value)); break;
        case FIELD_rsuMacAddress: pp->setRsuMacAddress(string2long(value)); break;
        case FIELD_sendTime: pp->setSendTime(string2simtime(value)); break;
        case FIELD_difficultyT: pp->setDifficultyT(string2long(value)); break;
        case FIELD_challengeX: pp->setChallengeX((value)); break;
        case FIELD_rsuDensity: pp->setRsuDensity(string2double(value)); break;
        case FIELD_meanSpeed: pp->setMeanSpeed(string2double(value)); break;
        case FIELD_threatLevel: pp->setThreatLevel(string2double(value)); break;
        case FIELD_isCalibration: pp->setIsCalibration(string2bool(value)); break;
        case FIELD_calibSeq: pp->setCalibSeq(string2long(value)); break;
        case FIELD_vehicleMacAddress: pp->setVehicleMacAddress(string2long(value)); break;
        case FIELD_targetPhysId: pp->setTargetPhysId((value)); break;
        default: throw omnetpp::cRuntimeError("Cannot set field %d of class 'VdfPuzzleMessage'", field);
    }
}

omnetpp::cValue VdfPuzzleMessageDescriptor::getFieldValue(omnetpp::any_ptr object, int field, int i) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldValue(object,field,i);
        field -= base->getFieldCount();
    }
    VdfPuzzleMessage *pp = omnetpp::fromAnyPtr<VdfPuzzleMessage>(object); (void)pp;
    switch (field) {
        case FIELD_puzzleId: return pp->getPuzzleId();
        case FIELD_rsuId: return pp->getRsuId();
        case FIELD_rsuMacAddress: return (omnetpp::intval_t)(pp->getRsuMacAddress());
        case FIELD_sendTime: return pp->getSendTime().dbl();
        case FIELD_difficultyT: return pp->getDifficultyT();
        case FIELD_challengeX: return pp->getChallengeX();
        case FIELD_rsuDensity: return pp->getRsuDensity();
        case FIELD_meanSpeed: return pp->getMeanSpeed();
        case FIELD_threatLevel: return pp->getThreatLevel();
        case FIELD_isCalibration: return pp->isCalibration();
        case FIELD_calibSeq: return pp->getCalibSeq();
        case FIELD_vehicleMacAddress: return (omnetpp::intval_t)(pp->getVehicleMacAddress());
        case FIELD_targetPhysId: return pp->getTargetPhysId();
        default: throw omnetpp::cRuntimeError("Cannot return field %d of class 'VdfPuzzleMessage' as cValue -- field index out of range?", field);
    }
}

void VdfPuzzleMessageDescriptor::setFieldValue(omnetpp::any_ptr object, int field, int i, const omnetpp::cValue& value) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount()){
            base->setFieldValue(object, field, i, value);
            return;
        }
        field -= base->getFieldCount();
    }
    VdfPuzzleMessage *pp = omnetpp::fromAnyPtr<VdfPuzzleMessage>(object); (void)pp;
    switch (field) {
        case FIELD_puzzleId: pp->setPuzzleId(omnetpp::checked_int_cast<int>(value.intValue())); break;
        case FIELD_rsuId: pp->setRsuId(omnetpp::checked_int_cast<int>(value.intValue())); break;
        case FIELD_rsuMacAddress: pp->setRsuMacAddress(omnetpp::checked_int_cast<long>(value.intValue())); break;
        case FIELD_sendTime: pp->setSendTime(value.doubleValue()); break;
        case FIELD_difficultyT: pp->setDifficultyT(omnetpp::checked_int_cast<int>(value.intValue())); break;
        case FIELD_challengeX: pp->setChallengeX(value.stringValue()); break;
        case FIELD_rsuDensity: pp->setRsuDensity(value.doubleValue()); break;
        case FIELD_meanSpeed: pp->setMeanSpeed(value.doubleValue()); break;
        case FIELD_threatLevel: pp->setThreatLevel(value.doubleValue()); break;
        case FIELD_isCalibration: pp->setIsCalibration(value.boolValue()); break;
        case FIELD_calibSeq: pp->setCalibSeq(omnetpp::checked_int_cast<int>(value.intValue())); break;
        case FIELD_vehicleMacAddress: pp->setVehicleMacAddress(omnetpp::checked_int_cast<long>(value.intValue())); break;
        case FIELD_targetPhysId: pp->setTargetPhysId(value.stringValue()); break;
        default: throw omnetpp::cRuntimeError("Cannot set field %d of class 'VdfPuzzleMessage'", field);
    }
}

const char *VdfPuzzleMessageDescriptor::getFieldStructName(int field) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldStructName(field);
        field -= base->getFieldCount();
    }
    switch (field) {
        default: return nullptr;
    };
}

omnetpp::any_ptr VdfPuzzleMessageDescriptor::getFieldStructValuePointer(omnetpp::any_ptr object, int field, int i) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount())
            return base->getFieldStructValuePointer(object, field, i);
        field -= base->getFieldCount();
    }
    VdfPuzzleMessage *pp = omnetpp::fromAnyPtr<VdfPuzzleMessage>(object); (void)pp;
    switch (field) {
        default: return omnetpp::any_ptr(nullptr);
    }
}

void VdfPuzzleMessageDescriptor::setFieldStructValuePointer(omnetpp::any_ptr object, int field, int i, omnetpp::any_ptr ptr) const
{
    omnetpp::cClassDescriptor *base = getBaseClassDescriptor();
    if (base) {
        if (field < base->getFieldCount()){
            base->setFieldStructValuePointer(object, field, i, ptr);
            return;
        }
        field -= base->getFieldCount();
    }
    VdfPuzzleMessage *pp = omnetpp::fromAnyPtr<VdfPuzzleMessage>(object); (void)pp;
    switch (field) {
        default: throw omnetpp::cRuntimeError("Cannot set field %d of class 'VdfPuzzleMessage'", field);
    }
}

}  // namespace vanet_c1c2

namespace omnetpp {

}  // namespace omnetpp

